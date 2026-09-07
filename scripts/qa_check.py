import json
import os
from PIL import Image
from mutagen.mp3 import MP3

DATA_PATH = os.path.join(os.path.dirname(__file__), "current_data.json")
ASSETS_DIR = os.path.join(os.path.dirname(__file__), "..", "assets")

with open(DATA_PATH, encoding="utf-8") as f:
    data = json.load(f)

# Which scenes ended up using a real archival photo rather than an AI render.
CREDITS_PATH = os.path.join(ASSETS_DIR, "media_credits.json")
credits = {}
if os.path.exists(CREDITS_PATH):
    try:
        with open(CREDITS_PATH, encoding="utf-8") as f:
            credits = json.load(f)
    except (json.JSONDecodeError, OSError):
        pass

report = {"scenes": [], "issues": [], "total_audio_duration": 0.0,
          "real_media_scenes": sorted(int(k) for k in credits)}

for scene in data["scenes"]:
    sid = scene["scene_id"]
    img = os.path.join(ASSETS_DIR, f"image_{sid}.png")
    aud = os.path.join(ASSETS_DIR, f"audio_{sid}.mp3")
    row = {"scene_id": sid}

    if not os.path.exists(img):
        report["issues"].append(f"Scene {sid}: image missing")
        row["image"] = "MISSING"
    else:
        w, h = Image.open(img).size
        row["image"] = f"{w}x{h}"
        row["source"] = "real" if str(sid) in credits else "ai"
        if (w, h) != (1080, 1920):
            report["issues"].append(f"Scene {sid}: image not 1080x1920 ({w}x{h})")

    if not os.path.exists(aud):
        report["issues"].append(f"Scene {sid}: audio missing")
        row["audio"] = "MISSING"
    else:
        dur = MP3(aud).info.length
        row["audio"] = f"{dur:.2f}s"
        report["total_audio_duration"] += dur
        if dur < 1.0:
            report["issues"].append(f"Scene {sid}: audio shorter than 1s ({dur:.2f}s)")

    report["scenes"].append(row)

report["total_audio_duration"] = round(report["total_audio_duration"], 2)
if not (35 <= report["total_audio_duration"] <= 55):
    report["issues"].append(f"Total duration {report['total_audio_duration']}s outside 35-55s target")

report["status"] = "PASS" if not report["issues"] else "FAIL"
print(json.dumps(report, indent=2, ensure_ascii=False))
