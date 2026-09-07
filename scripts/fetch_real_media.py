"""Fetch real, license-cleared archival imagery from Wikimedia Commons.

For a channel about documented historical mysteries, a real photograph of the
actual artifact, letter, person or place beats an AI impression of it — the
viewer can tell, and "this is the real thing" is itself a retention hook.

Reads `real_media_query` off each scene in current_data.json, searches Commons,
takes the best license-cleared match, normalises it to 1080x1920, and writes it
to assets/image_{sid}.png — the same path generate_images.py writes, so the rest
of the pipeline needs no special case. Scenes with no query, or no usable hit,
are left alone for AI generation to fill.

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

import numpy as np
import requests
from PIL import Image, ImageEnhance, ImageFilter

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_PATH = os.path.join(SCRIPT_DIR, "current_data.json")
ASSETS_DIR = os.path.join(SCRIPT_DIR, "..", "assets")
CREDITS_PATH = os.path.join(ASSETS_DIR, "media_credits.json")

API = "https://commons.wikimedia.org/w/api.php"
# Commons asks for a descriptive UA with contact info; a generic one gets 403s.
UA = "MysteryShortsBot/1.0 (https://github.com/hasanemreusta/mystery-shorts-bot)"

TARGET_W, TARGET_H = 1080, 1920
MIN_SOURCE_PX = 700          # below this, upscaling to 1080 wide looks mushy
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


# A landscape source may lose this fraction of its width to gain vertical size.
# Beyond this the subject itself starts getting clipped, which defeats the point
# of using the real photograph.
MAX_SIDE_CROP = 0.20


def _dark_fill(img, w, h):
    """Blurred blow-up of the source, darkened hard and graded to the edges.

    A plain blur of a photo with a white sky just yields a flat grey slab. The
    channel's look is dark and vignetted, so the fill is pushed most of the way
    to black and darkened further top and bottom — the archival frame then reads
    as sitting on a deliberate matte instead of floating in dead space.
    """
    src_w, src_h = img.size
    bg_w = max(w, int(h * src_w / src_h))
    bg = img.resize((bg_w, h), Image.LANCZOS)
    bg = bg.crop(((bg_w - w) // 2, 0, (bg_w - w) // 2 + w, h))
    bg = bg.filter(ImageFilter.GaussianBlur(34))
    bg = ImageEnhance.Brightness(bg).enhance(0.26)

    arr = np.asarray(bg).astype(np.float32)
    rows = np.linspace(-1.0, 1.0, h, dtype=np.float32)
    falloff = np.clip(1.10 - 0.85 * np.abs(rows) ** 1.5, 0.10, 1.0)
    arr *= falloff[:, None, None]
    return Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8))


def to_vertical(img):
    """1080x1920 without distorting or decapitating the subject.

    build_video.py hard-resizes whatever it is given onto the overscan canvas,
    so anything not already 9:16 would come out stretched — this has to hand
    back an exact 1080x1920 frame.
    """
    img = img.convert("RGB")
    w, h = img.size
    target_ratio = TARGET_W / TARGET_H

    if abs((w / h) - target_ratio) < 0.02:
        return img.resize((TARGET_W, TARGET_H), Image.LANCZOS)

    if w / h < target_ratio:
        # Taller than 9:16 — safe to crop height, subjects sit centred
        nh = int(w / target_ratio)
        img = img.crop((0, (h - nh) // 2, w, (h - nh) // 2 + nh))
        return img.resize((TARGET_W, TARGET_H), Image.LANCZOS)

    # Wider than 9:16. Trim a bounded amount off the sides first: every pixel
    # of width dropped buys height in the final frame, and a photo that fills
    # 55% of a Short reads far better than one filling 39%.
    min_w = max(int(w * (1.0 - MAX_SIDE_CROP)), int(h * target_ratio))
    if min_w < w:
        off = (w - min_w) // 2
        img = img.crop((off, 0, off + min_w, h))
        w = min_w

    fg_h = max(1, int(TARGET_W * h / w))
    if fg_h >= TARGET_H:
        return img.resize((TARGET_W, TARGET_H), Image.LANCZOS)

    canvas = _dark_fill(img, TARGET_W, TARGET_H)
    canvas.paste(img.resize((TARGET_W, fg_h), Image.LANCZOS), (0, (TARGET_H - fg_h) // 2))
    return canvas


def fetch_scene(scene, session, dry_run=False):
    sid = scene["scene_id"]
    query = (scene.get("real_media_query") or "").strip()
    if not query:
        print(f"[{sid}] no real_media_query - leaving for AI generation")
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
        print(f"[{sid}] no license-cleared match among {len(pages)} results - AI will fill this scene")
        return None

    print(f"      match: {best['title']} [{best['license']}] {best['width']}x{best['height']}")
    if dry_run:
        return {**best, "scene_id": sid, "query": query, "downloaded": False}

    out_path = os.path.join(ASSETS_DIR, f"image_{sid}.png")
    try:
        resp = session.get(best["url"], timeout=60)
        resp.raise_for_status()
        tmp = out_path + ".dl"
        with open(tmp, "wb") as f:
            f.write(resp.content)
        with Image.open(tmp) as im:
            to_vertical(im).save(out_path, "PNG")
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

    total = len(data["scenes"]) if not only else len(only)
    print(f"\nReal media: {got}/{total} scene(s). Remaining scenes need generate_images.py.")
    if got and not dry_run:
        need = [c for c in credits.values() if c["attribution_required"]]
        print(f"Credits written to {CREDITS_PATH} ({len(need)} require attribution in the description).")


if __name__ == "__main__":
    main()
