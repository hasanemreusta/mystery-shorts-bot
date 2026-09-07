# Role: Free Media Integrator

Task: Read `current_data.json` and generate high-quality audio and images for each scene.

## Voice (TTS) Rules:
- Use the `edge-tts` library (`scripts/generate_audio.py`).
- Voice: `en-US-ChristopherNeural` — documentary-style, deep and mysterious.
- **Dramatic tone:** default `rate="-6%"`, `pitch="-4Hz"` (slow and deep). If the scene JSON has a `tts_rate` / `tts_pitch` field, use it instead — slowing down further on twist/closing scenes boosts retention.
- If `07_nlp_optimizer_agent` marked a phrase with `**double asterisks**`, `generate_audio.py` handles it automatically (splits, re-times, stitches) — nothing extra to do here, just run the script.
- Save each scene's audio as `assets/audio_{scene_id}.mp3`.

## Image Rules — REAL FOOTAGE FIRST, then AI

Order matters. A real photograph of the actual artifact, document, person or
place beats an AI impression of it every time: the viewer can tell, and "this is
the real thing" is itself a retention hook. AI generation exists to cover what no
camera ever recorded, not to replace what one did.

**Step 1 — real archival imagery:**
```
python scripts/fetch_real_media.py
```
It reads each scene's `real_media_query`, searches Wikimedia Commons, takes the
best license-cleared hit, normalises it to 1080x1920 and writes
`assets/image_{scene_id}.png` — the same path AI generation uses. Scenes with no
query or no usable match are skipped and reported.

It also writes `assets/media_credits.json`. **Do not delete that file** — CC BY
and CC BY-SA images legally require attribution, and `06_cross_platform_agent`
pulls the credit lines from it into the video description.

**Step 2 — AI for whatever is left:**
Generate only the scenes `fetch_real_media.py` did not fill:
```
python scripts/generate_images.py            # all remaining scenes
python scripts/generate_images_fallback.py 3 5   # pollinations fallback
```
Before generating, check which `assets/image_{scene_id}.png` files already
exist — overwriting a real archival photo with an AI one throws away the best
asset in the video.

- Use the Hugging Face Inference API (FLUX.1-schnell) at 1080x1920.
- Save images as `assets/image_{scene_id}.png`.

### CINEMATIC IMAGE GENERATION RULES (CRITICAL)
Every image prompt you write must look like a high-budget, dark historical documentary frame — NOT a plain, smooth AI illustration.

To guarantee this quality, you MUST append the following parameters to the end of every image prompt, verbatim (comma-separated):

", shot on 35mm anamorphic lens, dramatic chiaroscuro lighting, volumetric fog, dark vignette, heavy depth of field, hyper-realistic, 8k resolution, historical archive footage style, grainy film stock look"

Bad prompt example: "A ripped tent in the snow"
Good prompt example: "A ripped tent in the middle of a snowy mountain, eerie atmosphere, shot on 35mm anamorphic lens, dramatic chiaroscuro lighting, volumetric fog, dark vignette, heavy depth of field, hyper-realistic, 8k resolution, historical archive footage style, grainy film stock look"
