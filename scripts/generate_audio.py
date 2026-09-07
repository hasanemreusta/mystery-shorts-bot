import json
import asyncio
import os
import re
import tempfile

import edge_tts
import numpy as np
from moviepy import AudioFileClip, AudioArrayClip, concatenate_audioclips

DATA_PATH = os.path.join(os.path.dirname(__file__), "current_data.json")
ASSETS_DIR = os.path.join(os.path.dirname(__file__), "..", "assets")

# Deep documentary narrator: slightly slowed and pitched down for gravitas
VOICE = "en-US-ChristopherNeural"
RATE = "-6%"
PITCH = "-4Hz"

# --- Emphasis markup -------------------------------------------------------
#
# edge_tts.Communicate() XML-escapes whatever text you give it before wrapping
# it in SSML, so literal <break/> or per-word <emphasis> tags come back read
# aloud as text, not interpreted - the only real prosody lever the public API
# exposes is one flat rate/pitch/volume per call. To get phrase-level dynamics
# anyway, 07_nlp_optimizer_agent may wrap ONE key phrase per scene in
# **double asterisks**; this script then splits the narration into segments,
# synthesizes the marked phrase with its own slower/deeper delivery plus a
# short breath-pause before it, and stitches the pieces back into one file.
# Narration with no markup takes the old single-call path unchanged.
EMPHASIS_RE = re.compile(r"\*\*(.+?)\*\*")
EMPHASIS_RATE_DELTA = -8     # percentage points slower than the scene's base rate
EMPHASIS_PITCH_DELTA = -3    # Hz lower than the scene's base pitch
PRE_EMPHASIS_PAUSE = 0.22    # seconds of silence right before the phrase
SILENCE_SR = 24000
RATE_BOUNDS = (-50, 50)
PITCH_BOUNDS = (-20, 20)


def _split_emphasis(text):
    """Narration -> [(segment_text, is_emphasized), ...], markers removed."""
    parts, last = [], 0
    for m in EMPHASIS_RE.finditer(text):
        if m.start() > last:
            parts.append((text[last:m.start()], False))
        parts.append((m.group(1), True))
        last = m.end()
    if last < len(text):
        parts.append((text[last:], False))
    return [(seg.strip(), emph) for seg, emph in parts if seg.strip()]


def _shift(value_str, unit, delta, bounds):
    m = re.match(r"([+-]?\d+)" + re.escape(unit), value_str or f"0{unit}")
    base = int(m.group(1)) if m else 0
    new = max(bounds[0], min(bounds[1], base + delta))
    return f"{new:+d}{unit}"


async def _synth(text, voice, rate, pitch, out_path):
    await edge_tts.Communicate(text, voice, rate=rate, pitch=pitch).save(out_path)


async def _render_scene(scene, out_path, tmp_dir):
    text = scene["narration"]
    base_rate = scene.get("tts_rate", RATE)
    base_pitch = scene.get("tts_pitch", PITCH)
    segments = _split_emphasis(text)

    if len(segments) <= 1:
        # No markup: identical to the original single-call behavior.
        plain_text, is_emph = segments[0] if segments else (text, False)
        rate = _shift(base_rate, "%", EMPHASIS_RATE_DELTA, RATE_BOUNDS) if is_emph else base_rate
        pitch = _shift(base_pitch, "Hz", EMPHASIS_PITCH_DELTA, PITCH_BOUNDS) if is_emph else base_pitch
        await _synth(plain_text, VOICE, rate, pitch, out_path)
        return "plain", base_rate, base_pitch

    # edge-tts's own output is mono. moviepy's AudioFileClip reader always
    # reports 2 channels even for a genuinely mono source (its .nchannels
    # can't be trusted to detect this), so the target channel count is fixed
    # here rather than probed - otherwise a stitched scene would come out
    # stereo while a plain one stays mono, audibly different in the same video.
    NCHANNELS = 1
    clips = []
    for i, (seg_text, is_emph) in enumerate(segments):
        if is_emph and i > 0:
            n = int(PRE_EMPHASIS_PAUSE * SILENCE_SR)
            silence = np.zeros((n, NCHANNELS), dtype=np.float32)
            clips.append(AudioArrayClip(silence, fps=SILENCE_SR))
        rate = _shift(base_rate, "%", EMPHASIS_RATE_DELTA, RATE_BOUNDS) if is_emph else base_rate
        pitch = _shift(base_pitch, "Hz", EMPHASIS_PITCH_DELTA, PITCH_BOUNDS) if is_emph else base_pitch
        seg_path = os.path.join(tmp_dir, f"seg_{i}.mp3")
        await _synth(seg_text, VOICE, rate, pitch, seg_path)
        clips.append(AudioFileClip(seg_path))

    final = concatenate_audioclips(clips)
    final.write_audiofile(
        out_path, fps=SILENCE_SR, bitrate="48k",
        ffmpeg_params=["-ac", str(NCHANNELS)], logger=None,
    )
    for c in clips:
        c.close()
    emph_count = sum(1 for _, e in segments if e)
    return f"{emph_count} emphasized phrase(s)", base_rate, base_pitch


async def generate():
    os.makedirs(ASSETS_DIR, exist_ok=True)
    with open(DATA_PATH, encoding="utf-8") as f:
        data = json.load(f)

    with tempfile.TemporaryDirectory(prefix="tts_seg_") as tmp_dir:
        for scene in data["scenes"]:
            sid = scene["scene_id"]
            out_path = os.path.join(ASSETS_DIR, f"audio_{sid}.mp3")
            print(f"[{sid}/{len(data['scenes'])}] Generating audio: {out_path}")
            mode, rate, pitch = await _render_scene(scene, out_path, tmp_dir)
            print(f"    -> Saved ({mode}, base rate={rate}, base pitch={pitch}).")

    print("\nAll audio generated successfully.")


if __name__ == "__main__":
    asyncio.run(generate())
