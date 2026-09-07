import json
import os
import time
from dotenv import load_dotenv
from huggingface_hub import InferenceClient
from PIL import Image

load_dotenv(os.path.join(os.path.dirname(__file__), "..", ".env"))

DATA_PATH = os.path.join(os.path.dirname(__file__), "current_data.json")
ASSETS_DIR = os.path.join(os.path.dirname(__file__), "..", "assets")

HF_TOKEN = os.getenv("HF_TOKEN")
MODEL = "black-forest-labs/FLUX.1-schnell"
TARGET_W, TARGET_H = 1080, 1920
# Generate at the final resolution. Asking for a smaller canvas and scaling up
# afterwards costs real detail (the old 768x1344 was a 1.4x upscale), and at
# this size FLUX is only ~4s slower per image.
GEN_W, GEN_H = TARGET_W, TARGET_H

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

def generate(only=None, force=False):
    if not HF_TOKEN:
        print("ERROR: HF_TOKEN not found.")
        return

    os.makedirs(ASSETS_DIR, exist_ok=True)
    client = InferenceClient(token=HF_TOKEN, provider="auto")

    with open(DATA_PATH, encoding="utf-8") as f:
        data = json.load(f)

    scenes = data["scenes"]
    for scene in scenes:
        sid = scene["scene_id"]
        if only and sid not in only:
            continue
        prompt = scene["image_prompt"] + ", 8k resolution, masterpiece, highly detailed, cinematic lighting, sharp focus, Unreal Engine 5 render"
        out_path = os.path.join(ASSETS_DIR, f"image_{sid}.png")

        # fetch_real_media.py runs first and writes to this same path. Silently
        # overwriting a real archival photograph with an AI impression of it
        # would throw away the strongest asset in the video, so existing files
        # are left alone unless --force says otherwise.
        if os.path.exists(out_path) and not force:
            print(f"[{sid}] already present ({os.path.getsize(out_path) // 1024} KB) - skipping (use --force to regenerate)")
            continue

        print(f"\n[{sid}/{len(scenes)}] Generating image...")
        print(f"    {prompt[:90]}...")

        for attempt in range(3):
            try:
                img = client.text_to_image(
                    prompt,
                    model=MODEL,
                    width=GEN_W,
                    height=GEN_H,
                )
                img = crop_to_vertical(img)
                img.save(out_path, "PNG")
                size = os.path.getsize(out_path)
                print(f"    -> Saved: {out_path} ({size // 1024} KB)")
                break
            except Exception as e:
                print(f"    Error (attempt {attempt+1}/3): {e}")
                if attempt < 2:
                    time.sleep(10)
        else:
            print(f"    !! Scene {sid} failed.")

        time.sleep(3)

    print("\nAll images completed.")


if __name__ == "__main__":
    import sys
    ids = {int(a) for a in sys.argv[1:] if not a.startswith("--")}
    generate(only=ids or None, force="--force" in sys.argv)
