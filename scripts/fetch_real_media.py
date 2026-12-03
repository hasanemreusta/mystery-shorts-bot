"""Fetch real, license-cleared archival imagery from Wikimedia Commons.

For a channel about documented historical mysteries, a real photograph of the
actual artifact, letter, person or place beats an AI impression of it — the
viewer can tell, and "this is the real thing" is itself a retention hook.

For every scene whose `visual.shot` is "photo", reads `visual.query`, searches
Commons, takes the best license-cleared match and saves it (original framing,
max 1800 px) to assets/photo_{sid}.jpg. The three.js renderer lays it on the
desk as a physical print. There is no AI fallback: a photo shot with no usable
photograph must be rewritten as another shot type.

Usage:
    python scripts/fetch_real_media.py           # every scene with a query
    python scripts/fetch_real_media.py 2 4       # only these scene ids
    python scripts/fetch_real_media.py --dry-run # search only, download nothing

Attribution for every fetched file lands in assets/media_credits.json, which
06_cross_platform_agent folds into the video description. CC BY / CC BY-SA
REQUIRE that credit line — do not drop it.
"""
import json
import os
import sys
import time

import requests
from PIL import Image

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_PATH = os.path.join(SCRIPT_DIR, "current_data.json")
ASSETS_DIR = os.path.join(SCRIPT_DIR, "..", "assets")
CREDITS_PATH = os.path.join(ASSETS_DIR, "media_credits.json")

API = "https://commons.wikimedia.org/w/api.php"
# Commons asks for a descriptive UA with contact info; a generic one gets 403s.
UA = "MysteryShortsBot/1.0 (https://github.com/hasanemreusta/mystery-shorts-bot)"


MIN_SOURCE_PX = 700          # below this the print looks soft even on a phone
SEARCH_LIMIT = 24

# Licenses we may legally use on a monetised YouTube channel, after cropping
# and colour-grading (i.e. creating a derivative work).
#
# Deliberately EXCLUDED and why:
#   *-nc-*  NonCommercial  - the channel carries ads / is monetisable
#   *-nd-*  NoDerivatives  - we crop, grade and pan across the image
#   fair use / unclear     - not a license at all
ALLOWED_LICENSE_TOKENS = (
    "cc0", "publicdomain", "public domain", "pd-", "pd ",
    "cc-by-1.0", "cc-by-2.0", "cc-by-2.5", "cc-by-3.0", "cc-by-4.0",
    "cc-by-sa-1.0", "cc-by-sa-2.0", "cc-by-sa-2.5", "cc-by-sa-3.0", "cc-by-sa-4.0",
)
BLOCKED_LICENSE_TOKENS = ("-nc", "noncommercial", "-nd", "noderiv", "fair use", "nonfree")

# Attribution is legally required for these; PD/CC0 is a courtesy credit only.
ATTRIBUTION_REQUIRED_PREFIXES = ("cc-by", "cc by")


def _clean(html):
    """extmetadata values arrive as small HTML fragments.

    Tags become spaces rather than nothing: Commons often nests the same text
    twice (`<a>Unknown author</a><span>Unknown author</span>`), and stripping
    the markup without a separator welds it into "Unknown authorUnknown author"
    — which would then be printed verbatim as a credit line.
    """
    if not html:
        return ""
    out, depth = [], 0
    for ch in str(html):
        if ch == "<":
            depth += 1
            out.append(" ")
        elif ch == ">":
            depth = max(0, depth - 1)
        elif depth == 0:
            out.append(ch)
    text = " ".join("".join(out).split())

    # Collapse the doubled-text case above into a single copy.
    half = len(text) // 2
    if len(text) % 2 == 1 and text[half] == " " and text[:half] == text[half + 1:]:
        return text[:half]
    return text


def license_verdict(meta):
    """(is_allowed, normalised_name, attribution_required)."""
    raw = " ".join(
        str(meta.get(k, {}).get("value", "")).lower()
        for k in ("License", "LicenseShortName", "UsageTerms")
    )
    if not raw.strip():
        return False, "unknown", True
    if any(tok in raw for tok in BLOCKED_LICENSE_TOKENS):
        return False, _clean(meta.get("LicenseShortName", {}).get("value")) or raw[:40], True
    if not any(tok in raw for tok in ALLOWED_LICENSE_TOKENS):
        return False, _clean(meta.get("LicenseShortName", {}).get("value")) or raw[:40], True

    name = _clean(meta.get("LicenseShortName", {}).get("value")) or "Public domain"
    needs_credit = any(raw.strip().startswith(p) or p in raw for p in ATTRIBUTION_REQUIRED_PREFIXES)
    # CC0 and PD contain no "cc-by" token, so the check above leaves them False.
    return True, name, needs_credit


def search_commons(query, session):
    params = {
        "action": "query",
        "format": "json",
        "generator": "search",
        "gsrsearch": query,
        "gsrnamespace": 6,          # File:
        "gsrlimit": SEARCH_LIMIT,
        "prop": "imageinfo",
        "iiprop": "url|size|extmetadata|mime",
    }
    r = session.get(API, params=params, timeout=30)
    r.raise_for_status()
    pages = (r.json().get("query") or {}).get("pages") or {}
    # generator=search returns an "index" per page preserving relevance order
    return sorted(pages.values(), key=lambda p: p.get("index", 999))


def pick_best(pages):
    """First license-cleared raster image big enough to use, in relevance order."""
    rejected = []
    for page in pages:
        info = (page.get("imageinfo") or [{}])[0]
        mime = info.get("mime", "")
        if not mime.startswith("image/") or "svg" in mime:
            continue
        w, h = info.get("width", 0), info.get("height", 0)
        if max(w, h) < MIN_SOURCE_PX:
            continue
        ok, lic, needs_credit = license_verdict(info.get("extmetadata") or {})
        if not ok:
            rejected.append((page.get("title", "?"), lic))
            continue
        return {
            "title": page.get("title", ""),
            "url": info.get("url"),
            "descriptionurl": info.get("descriptionurl"),
            "width": w,
            "height": h,
            "license": lic,
            "attribution_required": needs_credit,
            "author": _clean((info.get("extmetadata") or {}).get("Artist", {}).get("value")),
        }, rejected
    return None, rejected


MAX_SIDE = 1800   # the renderer prints it on a ~3 world-unit sheet; more is wasted


def to_print(img):
    """Keep the photograph's own framing - the renderer lays it on the desk as
    a physical print, so nothing is cropped to 9:16 any more."""
    img = img.convert("RGB")
    k = MAX_SIDE / max(img.size)
    if k < 1:
        img = img.resize((round(img.width * k), round(img.height * k)), Image.LANCZOS)
    return img


def _query(scene):
    v = scene.get("visual") or {}
    if v.get("shot") != "photo":
        return ""
    return (v.get("query") or scene.get("real_media_query") or "").strip()


def fetch_scene(scene, session, dry_run=False):
    sid = scene["scene_id"]
    query = _query(scene)
    if not query:
        return None

    print(f"[{sid}] searching Commons: {query!r}")
    try:
        pages = search_commons(query, session)
    except Exception as e:
        print(f"[{sid}] !! search failed: {e}")
        return None

    best, rejected = pick_best(pages)
    for title, lic in rejected[:3]:
        print(f"      rejected ({lic}): {title}")
    if not best:
        print(f"[{sid}] !! no license-cleared match among {len(pages)} results - "
              "rewrite this scene's visual as a non-photo shot (see 01_content_agent.md)")
        return None

    print(f"      match: {best['title']} [{best['license']}] {best['width']}x{best['height']}")
    if dry_run:
        return {**best, "scene_id": sid, "query": query, "downloaded": False}

    out_path = os.path.join(ASSETS_DIR, f"photo_{sid}.jpg")
    try:
        resp = session.get(best["url"], timeout=60)
        resp.raise_for_status()
        tmp = out_path + ".dl"
        with open(tmp, "wb") as f:
            f.write(resp.content)
        with Image.open(tmp) as im:
            to_print(im).save(out_path, "JPEG", quality=92)
        os.remove(tmp)
    except Exception as e:
        print(f"[{sid}] !! download/convert failed: {e}")
        return None

    print(f"      -> {out_path} ({os.path.getsize(out_path) // 1024} KB)")
    return {**best, "scene_id": sid, "query": query, "downloaded": True}


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    dry_run = "--dry-run" in sys.argv
    only = {int(a) for a in args} if args else None

    os.makedirs(ASSETS_DIR, exist_ok=True)
    with open(DATA_PATH, encoding="utf-8") as f:
        data = json.load(f)

    session = requests.Session()
    session.headers["User-Agent"] = UA

    # A full run starts the manifest from scratch. Merging into whatever was
    # left over would carry the previous video's credits into this one's
    # description — wrong attribution on both. Only a partial run (explicit
    # scene ids, i.e. retrying one scene) keeps the existing entries.
    credits = {}
    if only and os.path.exists(CREDITS_PATH):
        try:
            with open(CREDITS_PATH, encoding="utf-8") as f:
                credits = json.load(f)
        except (json.JSONDecodeError, OSError):
            credits = {}

    got = 0
    for scene in data["scenes"]:
        if only and scene["scene_id"] not in only:
            continue
        rec = fetch_scene(scene, session, dry_run=dry_run)
        if rec and rec.get("downloaded"):
            credits[str(rec["scene_id"])] = {
                "title": rec["title"],
                "source": rec["descriptionurl"],
                "license": rec["license"],
                "author": rec["author"],
                "attribution_required": rec["attribution_required"],
            }
            got += 1
        time.sleep(1)

    if not dry_run:
        with open(CREDITS_PATH, "w", encoding="utf-8") as f:
            json.dump(credits, f, indent=2, ensure_ascii=False)

    wanted = [sc["scene_id"] for sc in data["scenes"] if _query(sc) and (not only or sc["scene_id"] in only)]
    missing = [sid for sid in wanted if str(sid) not in credits]
    print(f"\nReal media: {got}/{len(wanted)} photo shot(s) fetched.")
    if missing and not dry_run:
        print(f"!! photo shots with no usable photograph: {missing}")
    if got and not dry_run:
        need = [c for c in credits.values() if c["attribution_required"]]
        print(f"Credits written to {CREDITS_PATH} ({len(need)} require attribution in the description).")
    return 2 if (missing and not dry_run) else 0


if __name__ == "__main__":
    sys.exit(main())
