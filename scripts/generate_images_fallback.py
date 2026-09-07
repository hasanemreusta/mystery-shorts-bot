"""Fallback image generator using pollinations.ai (no API key) for scenes
that the primary HF pipeline could not produce."""
import json
import os
import sys
import time
import urllib.parse

import requests
from PIL import Image
from io import BytesIO

DATA_PATH = os.path.join(os.path.dirname(__file__), "current_data.json")
ASSETS_DIR = os.path.join(os.path.dirname(__file__), "..", "assets")
TARGET_W, TARGET_H = 1080, 1920


def crop_to_vertical(img):
    if img.size == (TARGET_W, TARGET_H):
        return img
    w, h = img.size
    ratio = TARGET_W / TARGET_H
    if w / h > ratio:
        nw = int(h * ratio)
        img = img.crop(((w - nw) // 2, 0, (w - nw) // 2 + nw, h))
    else:
        nh = int(w / ratio)
        img = img.crop((0, (h - nh) // 2, w, (h - nh) // 2 + nh))
    return img.resize((TARGET_W, TARGET_H), Image.LANCZOS)


def generate(scene_ids, force=False):
    with open(DATA_PATH, encoding="utf-8") as f:
        data = json.load(f)

    for scene in data["scenes"]:
        sid = scene["scene_id"]
        if scene_ids and sid not in scene_ids:
            continue
        prompt = scene["image_prompt"]
        out_path = os.path.join(ASSETS_DIR, f"image_{sid}.png")

        # Same guard as generate_images.py: never silently paint over a real
        # archival photo fetched by fetch_real_media.py.
        if os.path.exists(out_path) and not force:
            print(f"[{sid}] already present - skipping (use --force to regenerate)")
            continue
        url = (
            "https://image.pollinations.ai/prompt/"
            + urllib.parse.quote(prompt)
            + f"?width={TARGET_W}&height={TARGET_H}&nologo=true&model=flux&seed=42"
        )
        print(f"[{sid}] Generating via Pollinations...")
        for attempt in range(3):
            try:
                r = requests.get(url, timeout=180)
                r.raise_for_status()
                img = Image.open(BytesIO(r.content)).convert("RGB")
                img = crop_to_vertical(img)
                img.save(out_path, "PNG")
                print(f"    -> Saved: {out_path} ({os.path.getsize(out_path) // 1024} KB)")
                break
            except Exception as e:
                print(f"    Error (attempt {attempt + 1}/3): {str(e)[:150]}")
                if attempt < 2:
                    time.sleep(15)
        else:
            print(f"    !! Scene {sid} failed.")
        time.sleep(3)


if __name__ == "__main__":
    ids = [int(a) for a in sys.argv[1:] if not a.startswith("--")]
    generate(ids, force="--force" in sys.argv)
