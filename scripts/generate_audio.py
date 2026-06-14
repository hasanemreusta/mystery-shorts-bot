import json
import asyncio
import os
import edge_tts

DATA_PATH = os.path.join(os.path.dirname(__file__), "current_data.json")
ASSETS_DIR = os.path.join(os.path.dirname(__file__), "..", "assets")
VOICE = "tr-TR-AhmetNeural"

async def generate():
    os.makedirs(ASSETS_DIR, exist_ok=True)
    with open(DATA_PATH, encoding="utf-8") as f:
        data = json.load(f)

    for scene in data["scenes"]:
        sid = scene["scene_id"]
        text = scene["narration"]
        out_path = os.path.join(ASSETS_DIR, f"audio_{sid}.mp3")
        print(f"[{sid}/{len(data['scenes'])}] Ses üretiliyor: {out_path}")
        communicate = edge_tts.Communicate(text, VOICE)
        await communicate.save(out_path)
        print(f"    -> Kaydedildi.")

    print("\nTüm sesler başarıyla oluşturuldu.")

asyncio.run(generate())
