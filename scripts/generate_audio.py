import json
import asyncio
import os
import edge_tts

DATA_PATH = os.path.join(os.path.dirname(__file__), "current_data.json")
ASSETS_DIR = os.path.join(os.path.dirname(__file__), "..", "assets")

# Deep documentary narrator: slightly slowed and pitched down for gravitas
VOICE = "en-US-ChristopherNeural"
RATE = "-6%"
PITCH = "-4Hz"

async def generate():
    os.makedirs(ASSETS_DIR, exist_ok=True)
    with open(DATA_PATH, encoding="utf-8") as f:
        data = json.load(f)

    for scene in data["scenes"]:
        sid = scene["scene_id"]
        text = scene["narration"]
        out_path = os.path.join(ASSETS_DIR, f"audio_{sid}.mp3")
        # Scene-level overrides let the script slow down for reveals
        rate = scene.get("tts_rate", RATE)
        pitch = scene.get("tts_pitch", PITCH)
        print(f"[{sid}/{len(data['scenes'])}] Generating audio (rate={rate}, pitch={pitch}): {out_path}")
        communicate = edge_tts.Communicate(text, VOICE, rate=rate, pitch=pitch)
        await communicate.save(out_path)
        print(f"    -> Saved.")

    print("\nAll audio generated successfully.")

asyncio.run(generate())
