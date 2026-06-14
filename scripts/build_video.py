import json
import os
from moviepy import ImageClip, AudioFileClip, concatenate_videoclips

DATA_PATH = os.path.join(os.path.dirname(__file__), "current_data.json")
ASSETS_DIR = os.path.join(os.path.dirname(__file__), "..", "assets")
OUTPUT_DIR = os.path.join(os.path.dirname(__file__), "..", "output")
OUTPUT_PATH = os.path.join(OUTPUT_DIR, "final_short.mp4")

W, H, FPS = 1080, 1920, 30

def ken_burns(img_path, duration):
    clip = ImageClip(img_path).with_duration(duration)
    # Hafif zoom-in: 1.0 -> 1.08 arası
    zoom_factor = lambda t: 1.0 + 0.08 * (t / duration)
    def make_frame(t):
        z = zoom_factor(t)
        frame = clip.get_frame(t)
        from PIL import Image
        import numpy as np
        pil = Image.fromarray(frame)
        new_w = int(W / z)
        new_h = int(H / z)
        left = (W - new_w) // 2
        top = (H - new_h) // 2
        pil = pil.crop((left, top, left + new_w, top + new_h))
        pil = pil.resize((W, H), Image.LANCZOS)
        return np.array(pil)
    from moviepy import VideoClip
    return VideoClip(make_frame, duration=duration).with_fps(FPS)

def build():
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    with open(DATA_PATH, encoding="utf-8") as f:
        data = json.load(f)

    clips = []
    for scene in data["scenes"]:
        sid = scene["scene_id"]
        img_path = os.path.join(ASSETS_DIR, f"image_{sid}.png")
        audio_path = os.path.join(ASSETS_DIR, f"audio_{sid}.mp3")

        if not os.path.exists(img_path):
            print(f"!! Görsel yok: {img_path}")
            continue
        if not os.path.exists(audio_path):
            print(f"!! Ses yok: {audio_path}")
            continue

        audio = AudioFileClip(audio_path)
        duration = audio.duration
        print(f"[{sid}/5] Sahne süresi: {duration:.1f}sn")

        video = ken_burns(img_path, duration)
        video = video.with_audio(audio)
        clips.append(video)

    if not clips:
        print("Hata: Hiç sahne yüklenemedi.")
        return

    print(f"\nVideo birleştiriliyor ({len(clips)} sahne)...")
    final = concatenate_videoclips(clips, method="compose")
    print(f"Toplam süre: {final.duration:.1f}sn")
    print(f"Kaydediliyor: {OUTPUT_PATH}")

    final.write_videofile(
        OUTPUT_PATH,
        fps=FPS,
        codec="libx264",
        audio_codec="aac",
        temp_audiofile=os.path.join(OUTPUT_DIR, "temp_audio.m4a"),
        remove_temp=True,
        logger="bar"
    )
    print(f"\nTamamlandı: {OUTPUT_PATH}")

build()
