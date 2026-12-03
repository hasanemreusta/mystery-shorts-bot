"""Pull real YouTube performance for every published Short and join it back to
the script that produced it.

This is the feedback loop the pipeline was missing: without it, 01_content_agent
picks topics on a single criterion ("not made before") and never learns which
hooks actually held viewers.

Writes two files:

  data/performance.jsonl   one record per video: metrics + the hook text,
                           scene tags and topic pulled from assets_archive/
  data/hook_insights.md    a short digest 01_content_agent reads before writing

Usage:
    python scripts/fetch_analytics.py              # refresh both files
    python scripts/fetch_analytics.py --no-consent # unattended; fails loudly
                                                   # instead of opening a browser

Requires a token carrying the analytics scopes - see scripts/yt_auth.py.
The YouTube Analytics API must also be enabled in the same Google Cloud project
as the Data API (console.cloud.google.com > APIs & Services > Library >
"YouTube Analytics API").
"""
import datetime as dt
import difflib
import json
import os
import re
import sys

from googleapiclient.errors import HttpError

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import yt_auth  # noqa: E402

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT_DIR = os.path.abspath(os.path.join(SCRIPT_DIR, ".."))
ARCHIVE_DIR = os.path.join(ROOT_DIR, "assets_archive")
DATA_DIR = os.path.join(ROOT_DIR, "data")
PERF_PATH = os.path.join(DATA_DIR, "performance.jsonl")
INSIGHTS_PATH = os.path.join(DATA_DIR, "hook_insights.md")

CORE_METRICS = (
    "views,estimatedMinutesWatched,averageViewDuration,averageViewPercentage,"
    "likes,comments,shares,subscribersGained"
)
# Analytics data lags ~2-3 days; videos younger than this have no stable numbers.
MIN_AGE_DAYS = 3
# Below this, a retention curve is noise rather than signal.
MIN_VIEWS_FOR_SIGNAL = 50


# --------------------------------------------------------------------------
# Local side: what did we actually make?
# --------------------------------------------------------------------------

def _norm(s):
    return re.sub(r"[^a-z0-9]+", "", (s or "").lower())


def load_archive_index():
    """Map normalised uploaded-title -> the script that produced it."""
    index = {}
    if not os.path.isdir(ARCHIVE_DIR):
        return index

    for name in sorted(os.listdir(ARCHIVE_DIR)):
        d = os.path.join(ARCHIVE_DIR, name)
        if not os.path.isdir(d):
            continue

        entry = {"archive_dir": "assets_archive/" + name, "slug": name}
        titles = []

        meta_path = os.path.join(d, "platform_metadata.json")
        if os.path.exists(meta_path):
            try:
                with open(meta_path, encoding="utf-8") as f:
                    yt = json.load(f).get("youtube", {})
                if yt.get("title"):
                    titles.append(yt["title"])
                entry["yt_tags"] = yt.get("tags", [])
            except (json.JSONDecodeError, OSError):
                pass

        data_path = os.path.join(d, "current_data.json")
        if os.path.exists(data_path):
            try:
                with open(data_path, encoding="utf-8") as f:
                    data = json.load(f)
                if data.get("title"):
                    titles.append(data["title"])
                scenes = data.get("scenes", [])
                entry["topic"] = data.get("topic")
                entry["scene_count"] = len(scenes)
                if scenes:
                    hook = scenes[0].get("narration", "")
                    entry["hook"] = hook
                    entry["hook_word_count"] = len(hook.split())
                    entry["hook_has_number"] = bool(re.search(r"\d", hook))
                    entry["hook_is_question"] = "?" in hook
                    entry["closer"] = scenes[-1].get("narration", "")
                    entry["sfx_tags"] = [s.get("sfx_tag") for s in scenes]
                    entry["shots"] = [(s.get("visual") or {}).get("shot") or s.get("camera_motion") for s in scenes]
                    entry["total_words"] = sum(
                        len(s.get("narration", "").split()) for s in scenes
                    )
            except (json.JSONDecodeError, OSError):
                pass

        entry["_titles"] = titles
        for t in titles:
            index.setdefault(_norm(t), entry)
        # Slug is the last-resort join key ("zodiac-killer_2026-08-13").
        index.setdefault(_norm(name.rsplit("_", 1)[0]), entry)

    return index


def match_archive(api_title, index):
    """Exact normalised match first, then a conservative fuzzy pass."""
    key = _norm(api_title)
    if key in index:
        return index[key]
    # Uploaded titles carry a "#Shorts" suffix the script title lacks.
    stripped = _norm(re.sub(r"#\w+", "", api_title))
    if stripped in index:
        return index[stripped]
    close = difflib.get_close_matches(stripped, list(index.keys()), n=1, cutoff=0.72)
    return index[close[0]] if close else None


# --------------------------------------------------------------------------
# Remote side: what did YouTube see?
# --------------------------------------------------------------------------

def iso8601_seconds(duration):
    m = re.match(r"^P(?:(\d+)D)?T(?:(\d+)H)?(?:(\d+)M)?(?:([\d.]+)S)?$", duration or "")
    if not m:
        return None
    d, h, mi, s = (float(x) if x else 0.0 for x in m.groups())
    return d * 86400 + h * 3600 + mi * 60 + s


def list_channel_videos(data_api):
    ch = data_api.channels().list(part="contentDetails,snippet", mine=True).execute()
    if not ch.get("items"):
        sys.exit("ERROR: no channel on this account.")
    channel_title = ch["items"][0]["snippet"]["title"]
    uploads = ch["items"][0]["contentDetails"]["relatedPlaylists"]["uploads"]

    ids, page = [], None
    while True:
        pl = (
            data_api.playlistItems()
            .list(part="contentDetails", playlistId=uploads, maxResults=50, pageToken=page)
            .execute()
        )
        ids += [i["contentDetails"]["videoId"] for i in pl["items"]]
        page = pl.get("nextPageToken")
        if not page:
            break

    videos = []
    for i in range(0, len(ids), 50):
        resp = (
            data_api.videos()
            .list(
                part="snippet,contentDetails,statistics,status",
                id=",".join(ids[i:i + 50]),
            )
            .execute()
        )
        for it in resp["items"]:
            stats = it.get("statistics", {})
            videos.append(
                {
                    "video_id": it["id"],
                    "title": it["snippet"]["title"],
                    "published_at": it["snippet"]["publishedAt"],
                    "privacy_status": it["status"]["privacyStatus"],
                    "duration_sec": iso8601_seconds(it["contentDetails"].get("duration")),
                    "views": int(stats.get("viewCount", 0)),
                    "likes": int(stats.get("likeCount", 0)),
                    "comments": int(stats.get("commentCount", 0)),
                }
            )
    return channel_title, videos


def fetch_core_metrics(analytics, videos, start_date, end_date):
    """One batched Analytics call per 200 videos, keyed by video id."""
    out = {}
    ids = [v["video_id"] for v in videos]
    for i in range(0, len(ids), 200):
        batch = ids[i:i + 200]
        try:
            resp = (
                analytics.reports()
                .query(
                    ids="channel==MINE",
                    startDate=start_date,
                    endDate=end_date,
                    metrics=CORE_METRICS,
                    dimensions="video",
                    filters="video==" + ",".join(batch),
                    maxResults=200,
                )
                .execute()
            )
        except HttpError as e:
            print("  ! core metrics failed for a batch: " + str(e))
            continue
        cols = [c["name"] for c in resp.get("columnHeaders", [])]
        for row in resp.get("rows", []):
            rec = dict(zip(cols, row))
            out[rec.pop("video")] = rec
    return out


def fetch_retention(analytics, video_id, start_date, end_date):
    """Audience-retention curve: 101 points from 0.00 to 1.00 of video length."""
    try:
        resp = (
            analytics.reports()
            .query(
                ids="channel==MINE",
                startDate=start_date,
                endDate=end_date,
                metrics="audienceWatchRatio,relativeRetentionPerformance",
                dimensions="elapsedVideoTimeRatio",
                filters="video==" + video_id,
            )
            .execute()
        )
    except HttpError:
        return None
    rows = resp.get("rows") or []
    if not rows:
        return None
    return [(float(r[0]), float(r[1]), float(r[2])) for r in sorted(rows, key=lambda r: r[0])]


def retention_at(curve, seconds, duration_sec):
    """Watch ratio at a wall-clock offset, via the nearest curve bucket."""
    if not curve or not duration_sec:
        return None
    target = min(seconds / duration_sec, 1.0)
    best = min(curve, key=lambda p: abs(p[0] - target))
    return round(best[1], 4)


# --------------------------------------------------------------------------

def build_records(allow_consent=True):
    data_api, analytics = yt_auth.youtube_analytics(allow_consent=allow_consent)
    channel_title, videos = list_channel_videos(data_api)
    print("Channel: " + channel_title + " - " + str(len(videos)) + " uploads")

    index = load_archive_index()
    print("Archive index: " + str(len({id(v) for v in index.values()})) + " produced scripts")

    today = dt.date.today()
    dates = [v["published_at"][:10] for v in videos if v.get("published_at")]
    start_date = min(dates) if dates else str(today - dt.timedelta(days=365))
    end_date = str(today)

    core = fetch_core_metrics(analytics, videos, start_date, end_date)
    print("Analytics rows: " + str(len(core)))

    records, unmatched = [], []
    for v in videos:
        rec = dict(v)
        rec["fetched_at"] = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")

        m = core.get(v["video_id"], {})
        rec["analytics_views"] = m.get("views")
        rec["estimated_minutes_watched"] = m.get("estimatedMinutesWatched")
        rec["avg_view_duration_sec"] = m.get("averageViewDuration")
        rec["avg_view_pct"] = m.get("averageViewPercentage")
        rec["shares"] = m.get("shares")
        rec["subscribers_gained"] = m.get("subscribersGained")

        age_days = (today - dt.date.fromisoformat(v["published_at"][:10])).days
        rec["age_days"] = age_days

        # Retention curves cost one call each - skip where they would be noise.
        if (
            v["privacy_status"] == "public"
            and v["views"] >= MIN_VIEWS_FOR_SIGNAL
            and age_days >= MIN_AGE_DAYS
        ):
            curve = fetch_retention(analytics, v["video_id"], start_date, end_date)
            if curve:
                rec["retention_curve"] = [[round(p[0], 2), round(p[1], 4)] for p in curve]
                rec["retention_1s"] = retention_at(curve, 1.0, v["duration_sec"])
                rec["retention_3s"] = retention_at(curve, 3.0, v["duration_sec"])
                rec["retention_10s"] = retention_at(curve, 10.0, v["duration_sec"])
                rel = [p[2] for p in curve if p[2]]
                rec["relative_retention"] = round(sum(rel) / len(rel), 4) if rel else None

        src = match_archive(v["title"], index)
        if src:
            for k, val in src.items():
                if not k.startswith("_"):
                    rec[k] = val
        else:
            unmatched.append(v["title"])

        records.append(rec)

    if unmatched:
        print("Unmatched to a local script (" + str(len(unmatched)) + "):")
        for t in unmatched:
            print("  - " + t)

    records.sort(key=lambda r: r["published_at"])
    return channel_title, records


# --------------------------------------------------------------------------
# Digest for 01_content_agent
# --------------------------------------------------------------------------

def _short_topic(rec):
    """Archived `topic` fields run to paragraph length; the digest needs a label."""
    t = rec.get("topic") or rec.get("title") or rec.get("slug") or "(untitled)"
    t = t.split("(")[0].split(";")[0].strip(" -,")
    return t if len(t) <= 70 else t[:67].rstrip() + "..."


def _median(xs):
    xs = sorted(x for x in xs if x is not None)
    if not xs:
        return None
    n = len(xs)
    return xs[n // 2] if n % 2 else (xs[n // 2 - 1] + xs[n // 2]) / 2


def write_insights(channel_title, records):
    public = [r for r in records if r["privacy_status"] == "public"]
    scored = [r for r in public if r.get("retention_3s") is not None]
    scored.sort(key=lambda r: r["retention_3s"], reverse=True)

    L = []
    L.append("# Hook performance insights")
    L.append("")
    L.append(
        "Channel: **" + channel_title + "** - generated " + str(dt.date.today())
        + " by `scripts/fetch_analytics.py`."
    )
    L.append("")
    L.append(
        "01_content_agent reads this before choosing a topic and writing scene 1. "
        "These are this channel's own numbers, not general advice."
    )
    L.append("")

    L.append("## Channel state")
    L.append("")
    L.append(
        "- Uploads: **" + str(len(records)) + "** (" + str(len(public))
        + " public, " + str(len(records) - len(public)) + " private/unlisted)"
    )
    if public:
        L.append("- Median views on a public video: **%.0f**" % _median([r["views"] for r in public]))
        L.append("- Best: **" + str(max(r["views"] for r in public)) + "** views")
        avp = _median([r.get("avg_view_pct") for r in public])
        if avp:
            L.append("- Median average-view-percentage: **%.1f%%**" % avp)
    if scored:
        L.append("- Median 3-second retention: **%.1f%%**" % (_median([r["retention_3s"] for r in scored]) * 100))
        if any(r["retention_3s"] > 1 for r in scored):
            L.append(
                "  _(YouTube's watch ratio can exceed 100% on Shorts — it counts replays, "
                "so a number above 100% means viewers looped that moment, a strong positive signal.)_"
            )
    L.append(
        "- Videos with enough traffic to score (" + str(MIN_VIEWS_FOR_SIGNAL)
        + "+ views, " + str(MIN_AGE_DAYS) + "+ days old): **" + str(len(scored)) + "**"
    )
    L.append("")

    if len(scored) < 5:
        L.append(
            "> Not enough scored videos yet to rank hooks. Keep publishing; this digest "
            "sharpens as the sample grows. Until then, treat the sections below as weak evidence."
        )
        L.append("")

    if scored:
        # Cap each side so a small sample can never put the same video in both
        # the HELD and LOST lists (e.g. 7 scored videos: top-5/bottom-5 would
        # overlap by 3). k=0 when there are too few distinct videos to split.
        k = min(5, len(scored) // 2)

        L.append("## Hooks that HELD viewers (copy this structure)")
        L.append("")
        if k == 0:
            L.append("_Only " + str(len(scored)) + " scored video(s) so far — too few to rank yet._")
            L.append("")
        for r in scored[:k]:
            L.append(
                "**%.0f%% at 3s**" % (r["retention_3s"] * 100)
                + " - " + str(r["views"]) + " views - " + _short_topic(r)
            )
            L.append("> " + (r.get("hook") or "(hook text not in archive)"))
            L.append("")

        L.append("## Hooks that LOST viewers (avoid this structure)")
        L.append("")
        if k == 0:
            L.append("_Only " + str(len(scored)) + " scored video(s) so far — too few to rank yet._")
            L.append("")
        for r in list(reversed(scored))[:k]:
            L.append(
                "**%.0f%% at 3s**" % (r["retention_3s"] * 100)
                + " - " + str(r["views"]) + " views - " + _short_topic(r)
            )
            L.append("> " + (r.get("hook") or "(hook text not in archive)"))
            L.append("")

    # Split-by-attribute comparisons. Weak at this sample size, but directional.
    def split(label, pred):
        yes = [r["retention_3s"] for r in scored if pred(r)]
        no = [r["retention_3s"] for r in scored if not pred(r)]
        if len(yes) >= 2 and len(no) >= 2:
            L.append(
                "- " + label + ": **%.1f%%** (n=%d) vs **%.1f%%** without (n=%d)"
                % (sum(yes) / len(yes) * 100, len(yes), sum(no) / len(no) * 100, len(no))
            )

    if len(scored) >= 6:
        L.append("## What correlates with holding the first 3 seconds")
        L.append("")
        split("Hook contains a number or year", lambda r: r.get("hook_has_number"))
        split("Hook is phrased as a question", lambda r: r.get("hook_is_question"))
        split("Hook under 20 words", lambda r: (r.get("hook_word_count") or 99) < 20)
        split("Video under 45 seconds", lambda r: (r.get("duration_sec") or 99) < 45)
        split("Title under 55 characters", lambda r: len(r["title"]) < 55)
        L.append("")
        L.append("_Small sample - treat as a nudge, not a law._")
        L.append("")

    L.append("## Rules for this run")
    L.append("")
    L.append("1. Do not reuse a topic listed in the memory file or present in `assets_archive/`.")
    if scored:
        L.append(
            "2. The best-performing hook shape on this channel so far is the one at the top of "
            "the HELD list (%.0f%% at 3s). Match its *structure*, not its topic."
            % (scored[0]["retention_3s"] * 100)
        )
    else:
        L.append("2. No retention signal yet - default to the contradiction hook formula.")
    L.append("3. Scene 1 must open a curiosity gap in under 20 words, with one concrete number.")
    L.append("")

    os.makedirs(DATA_DIR, exist_ok=True)
    with open(INSIGHTS_PATH, "w", encoding="utf-8") as f:
        f.write("\n".join(L))
    print("Wrote " + INSIGHTS_PATH)


def main():
    allow_consent = "--no-consent" not in sys.argv
    try:
        channel_title, records = build_records(allow_consent=allow_consent)
    except yt_auth.ScopeError as e:
        sys.exit("ERROR: " + str(e))
    except HttpError as e:
        if "accessNotConfigured" in str(e) or "has not been used" in str(e):
            sys.exit(
                "ERROR: the YouTube Analytics API is not enabled on this Google Cloud project.\n"
                "Enable it at console.cloud.google.com > APIs & Services > Library > "
                '"YouTube Analytics API", wait a minute, then re-run.'
            )
        raise

    os.makedirs(DATA_DIR, exist_ok=True)
    with open(PERF_PATH, "w", encoding="utf-8") as f:
        for r in records:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print("Wrote " + PERF_PATH + " (" + str(len(records)) + " records)")

    write_insights(channel_title, records)


if __name__ == "__main__":
    main()
