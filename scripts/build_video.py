import json
import os
import sys

FFMPEG_BIN = r"C:\Users\hasan\ffmpeg\ffmpeg-8.1.1-essentials_build\bin"
if os.path.isdir(FFMPEG_BIN) and FFMPEG_BIN not in os.environ.get("PATH", ""):
    os.environ["PATH"] = FFMPEG_BIN + os.pathsep + os.environ["PATH"]

import numpy as np
from PIL import Image
import whisper
from moviepy import (
    ImageClip, AudioFileClip, VideoClip, TextClip, ColorClip,
    CompositeVideoClip, CompositeAudioClip, concatenate_videoclips, vfx, afx,
)

DATA_PATH = os.path.join(os.path.dirname(__file__), "current_data.json")
ASSETS_DIR = os.path.join(os.path.dirname(__file__), "..", "assets")
OUTPUT_DIR = os.path.join(os.path.dirname(__file__), "..", "output")
OUTPUT_PATH = os.path.join(OUTPUT_DIR, "final_short.mp4")

W, H, FPS = 1080, 1920, 30
CROSSFADE = 0.2
TAIL_FADE = 1.5
ZOOM_PER_SEC = 0.02
SUB_FONT = r"C:\Windows\Fonts\impact.ttf"
SUB_CHUNK_SIZE = 3
SUB_Y_RATIO = 0.70

BG_MUSIC_PATH = os.path.join(ASSETS_DIR, "bg_music.mp3")
BG_MUSIC_URL = "https://incompetech.com/music/royalty-free/mp3-royaltyfree/Myst%20on%20the%20Moor.mp3"
BG_MUSIC_VOLUME = 0.1


def ensure_bg_music():
    if os.path.exists(BG_MUSIC_PATH) and os.path.getsize(BG_MUSIC_PATH) > 100 * 1024:
        return
    import urllib.request
    print(f"BGM missing, downloading: {BG_MUSIC_URL}")
    req = urllib.request.Request(BG_MUSIC_URL, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=60) as r, open(BG_MUSIC_PATH, "wb") as f:
        f.write(r.read())
    print(f"  -> saved {os.path.getsize(BG_MUSIC_PATH) // 1024} KB")


def ken_burns(img_path, duration):
    base = np.array(Image.open(img_path).convert("RGB").resize((W, H), Image.LANCZOS))
    def make_frame(t):
        z = 1.0 + ZOOM_PER_SEC * t
        new_w = int(W / z)
        new_h = int(H / z)
        left = (W - new_w) // 2
        top = (H - new_h) // 2
        pil = Image.fromarray(base).crop((left, top, left + new_w, top + new_h))
        pil = pil.resize((W, H), Image.LANCZOS)
        return np.array(pil)
    return VideoClip(make_frame, duration=duration).with_fps(FPS)


def subtitle_clips(audio_path, scene_start, scene_duration, model):
    result = model.transcribe(audio_path, word_timestamps=True, fp16=False, language="en")
    words = []
    for seg in result.get("segments", []):
        for w in seg.get("words", []):
            token = w["word"].strip()
            if not token:
                continue
            words.append((token, max(0.0, float(w["start"])), min(scene_duration, float(w["end"]))))

    clips = []
    y_pos = int(H * SUB_Y_RATIO)
    for i in range(0, len(words), SUB_CHUNK_SIZE):
        chunk = words[i:i + SUB_CHUNK_SIZE]
        text = " ".join(t for t, _, _ in chunk).upper()
        start = chunk[0][1]
        end = chunk[-1][2]
        if end <= start:
            continue
        txt = TextClip(
            font=SUB_FONT,
            text=text,
            font_size=95,
            color="yellow",
            stroke_color="black",
            stroke_width=3,
            method="caption",
            size=(int(W * 0.85), None),
            text_align="center",
            margin=(20, 20),
        ).with_start(scene_start + start).with_duration(end - start).with_position(("center", y_pos))
        clips.append(txt)
    return clips


def build():
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    with open(DATA_PATH, encoding="utf-8") as f:
        data = json.load(f)

    print("Loading Whisper model (base)...")
    model = whisper.load_model("base")

    scene_videos = []
    all_subs = []
    cursor = 0.0

    for scene in data["scenes"]:
        sid = scene["scene_id"]
        img_path = os.path.join(ASSETS_DIR, f"image_{sid}.png")
        audio_path = os.path.join(ASSETS_DIR, f"audio_{sid}.mp3")
        if not (os.path.exists(img_path) and os.path.exists(audio_path)):
            print(f"!! Missing assets for scene {sid}")
            continue

        audio = AudioFileClip(audio_path)
        duration = audio.duration
        print(f"[{sid}/5] {duration:.2f}s — transcribing...")

        video = ken_burns(img_path, duration).with_audio(audio)
        if sid > 1:
            video = video.with_effects([vfx.CrossFadeIn(CROSSFADE)])
        scene_videos.append(video)

        all_subs.extend(subtitle_clips(audio_path, cursor, duration, model))
        cursor += duration - (CROSSFADE if sid > 1 else 0)

    print(f"\nCompositing {len(scene_videos)} scenes + {len(all_subs)} word clips...")
    base_track = concatenate_videoclips(scene_videos, method="compose", padding=-CROSSFADE)

    tail = ColorClip(size=(W, H), color=(0, 0, 0), duration=TAIL_FADE).with_fps(FPS)
    full_base = concatenate_videoclips([base_track, tail], method="compose")

    final = CompositeVideoClip([full_base, *all_subs], size=(W, H)).with_duration(full_base.duration)

    ensure_bg_music()
    narration = final.audio
    bgm = AudioFileClip(BG_MUSIC_PATH).with_effects([
        afx.MultiplyVolume(BG_MUSIC_VOLUME),
        afx.AudioLoop(duration=final.duration),
    ])
    final = final.with_audio(CompositeAudioClip([narration, bgm]))

    print(f"Total duration: {final.duration:.2f}s\nWriting: {OUTPUT_PATH}")
    final.write_videofile(
        OUTPUT_PATH,
        fps=FPS,
        codec="libx264",
        audio_codec="aac",
        temp_audiofile=os.path.join(OUTPUT_DIR, "temp_audio.m4a"),
        remove_temp=True,
        threads=4,
    )
    print(f"\nDone: {OUTPUT_PATH}")


if __name__ == "__main__":
    build()
