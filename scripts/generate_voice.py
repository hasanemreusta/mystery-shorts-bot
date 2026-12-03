"""Narration + word-exact timeline.

Replaces generate_audio.py + the Whisper pass the old editor ran. edge-tts
already knows when it speaks every word (WordBoundary events), so instead of
synthesizing audio and then *guessing* the timings back with speech
recognition, this asks for the boundaries during synthesis and keeps them.
Subtitles and every word-cued animation in the three.js renderer are driven
from those exact offsets.

Outputs:
    assets/voice.wav        the whole narration laid out on the final timeline
    assets/timeline.json    scene windows + every word's start/end (seconds)

Usage:
    python scripts/generate_voice.py
"""
import asyncio
import json
import os
import re
import subprocess
import sys
import tempfile
import wave

import edge_tts
import numpy as np

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_PATH = os.path.join(SCRIPT_DIR, "current_data.json")
ASSETS_DIR = os.path.join(SCRIPT_DIR, "..", "assets")
VOICE_PATH = os.path.join(ASSETS_DIR, "voice.wav")
TIMELINE_PATH = os.path.join(ASSETS_DIR, "timeline.json")

VOICE = "en-US-ChristopherNeural"
RATE = "-6%"
PITCH = "-4Hz"
SR = 48000

# Timeline layout. The gap between scenes is where the picture cuts and the
# SFX transient lands: a breath, not dead air.
LEAD_IN = 0.12        # first word starts almost immediately - the hook can't wait
SCENE_GAP = 0.42      # silence between one scene's last word and the next's first
TAIL = 2.2            # hold on the closing question after the last word

# Emphasis (**phrase**) - see agents/07_nlp_optimizer_agent.md
EMPHASIS_RE = re.compile(r"\*\*(.+?)\*\*")
EMPHASIS_RATE_DELTA = -8
EMPHASIS_PITCH_DELTA = -3
PRE_EMPHASIS_PAUSE = 0.22
RATE_BOUNDS = (-50, 50)
PITCH_BOUNDS = (-20, 20)
TICKS = 10_000_000    # edge-tts offsets are in 100 ns units


def _ffmpeg():
    import shutil
    exe = shutil.which("ffmpeg")
    if exe:
        return exe
    import imageio_ffmpeg
    return imageio_ffmpeg.get_ffmpeg_exe()


def _split_emphasis(text):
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
    return f"{max(bounds[0], min(bounds[1], base + delta)):+d}{unit}"


def _norm(s):
    return re.sub(r"[^0-9a-z]", "", s.lower())


def _decode_mp3(mp3_bytes):
    with tempfile.NamedTemporaryFile(suffix=".mp3", delete=False) as f:
        f.write(mp3_bytes)
        src = f.name
    try:
        out = subprocess.run(
            [_ffmpeg(), "-hide_banner", "-loglevel", "error", "-i", src,
             "-ac", "1", "-ar", str(SR), "-f", "f32le", "-"],
            capture_output=True, check=True,
        ).stdout
    finally:
        os.remove(src)
    return np.frombuffer(out, dtype=np.float32).copy()


async def _synth(text, rate, pitch):
    """-> (mono float32 @ SR, [(word, start_s, end_s), ...])"""
    comm = edge_tts.Communicate(text, VOICE, rate=rate, pitch=pitch, boundary="WordBoundary")
    audio, bounds = bytearray(), []
    async for chunk in comm.stream():
        if chunk["type"] == "audio":
            audio.extend(chunk["data"])
        elif chunk["type"] == "WordBoundary":
            s = chunk["offset"] / TICKS
            bounds.append((chunk["text"], s, s + chunk["duration"] / TICKS))
    if not audio:
        raise RuntimeError(f"edge-tts returned no audio for: {text[:60]!r}")
    return _decode_mp3(bytes(audio)), bounds


def _align(tokens, bounds):
    """Map edge-tts boundary words back onto the script's own tokens, so
    subtitles keep the script's punctuation/casing and numbers that the voice
    reads as several words ("1872" -> "eighteen seventy two") still land on
    one token. Unmatched tokens are interpolated from their neighbours."""
    tn = [_norm(t) for t in tokens]
    spans = [None] * len(tokens)
    consumed = [""] * len(tokens)
    j = 0
    for text, s, e in bounds:
        bn = _norm(text)
        if not bn:
            continue
        hit = None
        for k in range(j, min(j + 4, len(tokens))):
            if not tn[k]:
                continue
            full = len(consumed[k]) >= len(tn[k])
            if k == j and full and spans[k] is not None:
                continue
            if tn[k].startswith(consumed[k] + bn) or bn in tn[k] or tn[k] in bn:
                hit = k
                break
        if hit is None:
            # A spoken expansion of a number/abbreviation: glue to the
            # current token if it's numeric, otherwise drop the boundary.
            if j < len(tokens) and spans[j] is not None and not tn[j].isalpha():
                spans[j] = (spans[j][0], e)
            continue
        spans[hit] = (s, e) if spans[hit] is None else (spans[hit][0], e)
        consumed[hit] += bn
        j = hit

    # interpolate holes
    known = [i for i, sp in enumerate(spans) if sp]
    if not known:
        return None
    for i, sp in enumerate(spans):
        if sp:
            continue
        prev = max((k for k in known if k < i), default=None)
        nxt = min((k for k in known if k > i), default=None)
        a = spans[prev][1] if prev is not None else spans[nxt][0]
        b = spans[nxt][0] if nxt is not None else spans[prev][1] + 0.3
        spans[i] = (a, max(a + 0.05, b))
    return spans


async def _scene_audio(scene):
    """-> (audio, [{text, start, end, emph}]) relative to scene voice start."""
    base_rate = scene.get("tts_rate", RATE)
    base_pitch = scene.get("tts_pitch", PITCH)
    segments = _split_emphasis(scene["narration"])
    pieces, words, cursor = [], [], 0.0
    for i, (seg, emph) in enumerate(segments):
        if emph and i > 0:
            pad = np.zeros(int(PRE_EMPHASIS_PAUSE * SR), dtype=np.float32)
            pieces.append(pad)
            cursor += len(pad) / SR
        rate = _shift(base_rate, "%", EMPHASIS_RATE_DELTA, RATE_BOUNDS) if emph else base_rate
        pitch = _shift(base_pitch, "Hz", EMPHASIS_PITCH_DELTA, PITCH_BOUNDS) if emph else base_pitch
        audio, bounds = await _synth(seg, rate, pitch)
        tokens = seg.split()
        spans = _align(tokens, bounds) or [(0, 0)] * len(tokens)
        if i < len(segments) - 1 and bounds:
            # trim this piece's trailing silence so stitched phrases flow
            cut = int(min(len(audio), (bounds[-1][2] + 0.12) * SR))
            audio = audio[:cut]
        for tok, (s, e) in zip(tokens, spans):
            words.append({"text": tok, "start": round(cursor + s, 3),
                          "end": round(cursor + e, 3), "emph": emph})
        pieces.append(audio)
        cursor += len(audio) / SR
    audio = np.concatenate(pieces)
    # trim the scene's own trailing silence (edge-tts pads ~0.5 s)
    if words:
        end = int(min(len(audio), (words[-1]["end"] + 0.18) * SR))
        loud = np.nonzero(np.abs(audio) > 10 ** (-48 / 20))[0]
        if len(loud):
            end = max(end, min(len(audio), loud[-1] + int(0.04 * SR)))
        audio = audio[:end]
    return audio, words


async def main():
    os.makedirs(ASSETS_DIR, exist_ok=True)
    with open(DATA_PATH, encoding="utf-8") as f:
        data = json.load(f)

    scenes_out, tracks = [], []
    t = 0.0
    n = len(data["scenes"])
    for idx, scene in enumerate(data["scenes"]):
        sid = scene["scene_id"]
        audio, words = await _scene_audio(scene)
        lead = LEAD_IN if idx == 0 else SCENE_GAP / 2
        start = t
        voice_start = start + lead
        voice_end = voice_start + len(audio) / SR
        end = voice_end + (TAIL if idx == n - 1 else SCENE_GAP / 2)
        tracks.append((voice_start, audio))
        scenes_out.append({
            "scene_id": sid,
            "start": round(start, 3), "end": round(end, 3),
            "voice_start": round(voice_start, 3), "voice_end": round(voice_end, 3),
            "words": [{**w, "start": round(w["start"] + voice_start, 3),
                       "end": round(w["end"] + voice_start, 3)} for w in words],
        })
        print(f"[{sid}/{n}] {len(audio)/SR:5.2f}s voice, {len(words)} words "
              f"({start:.2f} -> {end:.2f})")
        t = end

    total = t
    mix = np.zeros(int(total * SR) + SR, dtype=np.float32)
    for start, audio in tracks:
        i = int(start * SR)
        mix[i:i + len(audio)] += audio
    mix = mix[:int(total * SR)]
    pcm = (np.clip(mix, -1, 1) * 32767).astype(np.int16)
    with wave.open(VOICE_PATH, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(pcm.tobytes())

    with open(TIMELINE_PATH, "w", encoding="utf-8") as f:
        json.dump({"total": round(total, 3), "sample_rate": SR, "scenes": scenes_out},
                  f, indent=1, ensure_ascii=False)
    print(f"\nvoice.wav + timeline.json written - total {total:.2f}s")


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except Exception as e:  # noqa: BLE001
        print(f"!! voice generation failed: {e}", file=sys.stderr)
        sys.exit(1)
