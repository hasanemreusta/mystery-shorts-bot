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

def crop_to_vertical(img):
    w, h = img.size
    ratio = TARGET_W / TARGET_H
    if w / h > ratio:
        nw = int(h * ratio)
        img = img.crop(((w - nw) // 2, 0, (w - nw) // 2 + nw, h))
    else:
        nh = int(w / ratio)
        img = img.crop((0, (h - nh) // 2, w, (h - nh) // 2 + nh))
    return img.resize((TARGET_W, TARGET_H), Image.LANCZOS)

def generate():
    if not HF_TOKEN:
        print("HATA: HF_TOKEN bulunamadı.")
        return

    os.makedirs(ASSETS_DIR, exist_ok=True)
    client = InferenceClient(token=HF_TOKEN, provider="hf-inference")

    with open(DATA_PATH, encoding="utf-8") as f:
        data = json.load(f)

    scenes = data["scenes"]
    for scene in scenes:
        sid = scene["scene_id"]
        prompt = scene["image_prompt"] + ", 8k resolution, masterpiece, highly detailed, cinematic lighting, sharp focus, Unreal Engine 5 render"
        out_path = os.path.join(ASSETS_DIR, f"image_{sid}.png")

        print(f"\n[{sid}/{len(scenes)}] Görsel üretiliyor...")
        print(f"    {prompt[:90]}...")

        for attempt in range(3):
            try:
                img = client.text_to_image(
                    prompt,
                    model=MODEL,
                    width=1024,
                    height=1024,
                )
                img = crop_to_vertical(img)
                img.save(out_path, "PNG")
                size = os.path.getsize(out_path)
                print(f"    -> Kaydedildi: {out_path} ({size // 1024} KB)")
                break
            except Exception as e:
                print(f"    Hata (deneme {attempt+1}/3): {e}")
                if attempt < 2:
                    time.sleep(10)
        else:
            print(f"    !! Sahne {sid} başarısız.")

        time.sleep(3)

    print("\nTüm görseller tamamlandı.")

generate()
