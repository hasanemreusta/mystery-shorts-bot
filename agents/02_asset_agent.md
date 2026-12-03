# Role: Voice, Archive & Sound Producer

Task: Turn `scripts/current_data.json` into everything the renderer needs: the
narration with word-exact timings, any real archival photographs, and the
finished sound mix. **No images are generated** — the picture is built by the
three.js renderer (`agents/03_editor_agent.md`) from the script's `visual`
fields.

Run these three steps in order. Each writes to `assets/`.

## 1. Voice + timeline
```
python scripts/generate_voice.py
```
- edge-tts, voice `en-US-ChristopherNeural`, default `rate="-6%"`, `pitch="-4Hz"`;
  a scene's own `tts_rate` / `tts_pitch` override that.
- A `**marked phrase**` (from `07_nlp_optimizer_agent`) is synthesized slower and
  deeper with a breath-pause before it — handled automatically.
- Word timings come from edge-tts's own WordBoundary events during synthesis —
  no speech recognition, no guessing. They drive the subtitles and every
  `*_cue` in the script.
- Writes `assets/voice.wav` (whole narration on the final timeline) and
  `assets/timeline.json` (scene windows + every word's start/end).
- Check the printed total: 35-58 s. Too long → ask `07` to trim narration and
  re-run; don't speed the voice up past `+0%`.

## 2. Real archival photographs (only if a scene uses the `photo` shot)
```
python scripts/fetch_real_media.py
```
- For each `photo` shot, searches Wikimedia Commons with `visual.query`, keeps
  only license-cleared files (PD, CC0, CC BY, CC BY-SA — never NC/ND) and
  saves `assets/photo_{scene_id}.jpg` in the photo's own framing.
- Writes `assets/media_credits.json`. **Do not delete it** — CC BY / CC BY-SA
  legally require the credit line, which `06_cross_platform_agent` puts in the
  description.
- Exit code 2 = some photo shot found no usable photograph. There is **no AI
  fallback**: rewrite that scene's `visual` as another shot (a `document`
  summarising the evidence, a `location`, a `date`…), re-run
  `qa_check.py --schema`, and continue. Then re-run `generate_voice.py` only if
  you changed narration.

## 3. Sound mix
```
python scripts/mix_audio.py
```
- Lays each scene's procedural SFX (`scripts/sound_design.py` — synthesized,
  not samples) under its window, a soft air-push on every cut, and the music
  bed ducked under the voice; masters to -14 LUFS.
- Writes `assets/mix.wav`. If `assets/bg_music.mp3` is missing it is
  re-downloaded (royalty-free); if that fails the mix is built without music
  and says so — note it in your summary.
