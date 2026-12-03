"""Final sound mix: narration + per-scene procedural SFX + music bed,
mastered to -14 LUFS. Reads assets/voice.wav + assets/timeline.json
(generate_voice.py), writes assets/mix.wav, which the three.js renderer muxes
under the picture.

Usage:
    python scripts/mix_audio.py
"""
import json
import os
import re
import subprocess
import sys
import wave

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sound_design  # noqa: E402

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_PATH = os.path.join(SCRIPT_DIR, "current_data.json")
ASSETS_DIR = os.path.join(SCRIPT_DIR, "..", "assets")
VOICE_PATH = os.path.join(ASSETS_DIR, "voice.wav")
TIMELINE_PATH = os.path.join(ASSETS_DIR, "timeline.json")
MIX_PATH = os.path.join(ASSETS_DIR, "mix.wav")
BG_MUSIC_PATH = os.path.join(ASSETS_DIR, "bg_music.mp3")
BG_MUSIC_URL = "https://incompetech.com/music/royalty-free/mp3-royaltyfree/Myst%20on%20the%20Moor.mp3"

SR = 48000
BGM_VOLUME = 0.10
BGM_DUCK = 0.6           # music sits lower while the narrator speaks
CUT_WHOOSH_VOLUME = 0.12  # a soft air-push on every picture cut

LOUDNESS = "I=-14:TP=-1:LRA=11"


def _ffmpeg():
    import shutil
    exe = shutil.which("ffmpeg")
    if exe:
        return exe
    import imageio_ffmpeg
    return imageio_ffmpeg.get_ffmpeg_exe()


def _read_wav_mono(path):
    with wave.open(path, "rb") as w:
        assert w.getframerate() == SR and w.getsampwidth() == 2
        raw = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16)
        ch = w.getnchannels()
    a = raw.astype(np.float32) / 32768
    return a.reshape(-1, ch).mean(axis=1) if ch > 1 else a


def _decode(path):
    out = subprocess.run(
        [_ffmpeg(), "-hide_banner", "-loglevel", "error", "-i", path,
         "-ac", "1", "-ar", str(SR), "-f", "f32le", "-"],
        capture_output=True, check=True).stdout
    return np.frombuffer(out, dtype=np.float32).copy()


def _resample(x, src_sr):
    if src_sr == SR:
        return x
    n = int(len(x) * SR / src_sr)
    return np.interp(np.linspace(0, len(x) - 1, n), np.arange(len(x)), x).astype(np.float32)


def ensure_bg_music():
    if os.path.exists(BG_MUSIC_PATH) and os.path.getsize(BG_MUSIC_PATH) > 100 * 1024:
        return True
    try:
        import urllib.request
        print(f"BGM missing, downloading: {BG_MUSIC_URL}")
        req = urllib.request.Request(BG_MUSIC_URL, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=60) as r, open(BG_MUSIC_PATH, "wb") as f:
            f.write(r.read())
        return True
    except Exception as e:  # noqa: BLE001
        print(f"  !! BGM unavailable ({e}); mixing without music")
        return False


def _envelope_follow(x, win):
    """Smoothed |x| for ducking."""
    k = np.ones(win, dtype=np.float32) / win
    return np.convolve(np.abs(x), k, mode="same")


def main():
    with open(DATA_PATH, encoding="utf-8") as f:
        data = json.load(f)
    with open(TIMELINE_PATH, encoding="utf-8") as f:
        tl = json.load(f)
    by_id = {s["scene_id"]: s for s in data["scenes"]}

    voice = _read_wav_mono(VOICE_PATH)
    n = len(voice)
    bed = np.zeros(n, dtype=np.float32)

    for i, sc in enumerate(tl["scenes"]):
        scene = by_id.get(sc["scene_id"], {})
        dur = sc["end"] - sc["start"]
        sfx = sound_design.make_sfx(scene.get("sfx_tag", ""), dur)
        if sfx is not None:
            sfx = _resample(sfx, sound_design.SFX_SR)
            a = int(sc["start"] * SR)
            seg = sfx[:max(0, n - a)]
            bed[a:a + len(seg)] += seg
        if i > 0:
            wh = _resample(sound_design._whoosh(0.6), sound_design.SFX_SR)
            wh = wh / (np.abs(wh).max() + 1e-9) * CUT_WHOOSH_VOLUME
            a = max(0, int(sc["start"] * SR) - len(wh) // 2)
            seg = wh[:max(0, n - a)]
            bed[a:a + len(seg)] += seg

    music = np.zeros(n, dtype=np.float32)
    if ensure_bg_music():
        m = _decode(BG_MUSIC_PATH)
        if len(m):
            reps = int(np.ceil(n / len(m)))
            m = np.tile(m, reps)[:n]
            env = _envelope_follow(voice, int(0.25 * SR))
            duck = 1.0 - BGM_DUCK * np.clip(env / (env.max() + 1e-9) * 3, 0, 1)
            fade_in = np.clip(np.arange(n) / (1.0 * SR), 0, 1)
            fade_out = np.clip((n - np.arange(n)) / (2.0 * SR), 0, 1)
            music = m * BGM_VOLUME * duck * fade_in * fade_out

    mix = voice + bed + music
    stereo = np.column_stack([mix, mix])
    tmp = MIX_PATH + ".raw.wav"
    pcm = (np.clip(stereo, -1, 1) * 32767).astype(np.int16)
    with wave.open(tmp, "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(pcm.tobytes())

    # two-pass EBU R128 to -14 LUFS (what Shorts/TikTok normalise to)
    ff = _ffmpeg()
    probe = subprocess.run(
        [ff, "-hide_banner", "-nostats", "-i", tmp,
         "-af", f"loudnorm={LOUDNESS}:print_format=json", "-f", "null", "-"],
        capture_output=True, text=True)
    stats = None
    for block in re.findall(r"\{[^{}]*\}", probe.stderr):
        if '"input_i"' in block:
            stats = json.loads(block)
    if stats is None:
        os.replace(tmp, MIX_PATH)
        print("!! loudness analysis failed; mix written un-normalised")
        return
    measured = (f":measured_I={stats['input_i']}:measured_TP={stats['input_tp']}"
                f":measured_LRA={stats['input_lra']}:measured_thresh={stats['input_thresh']}"
                f":offset={stats['target_offset']}:linear=true")
    subprocess.run(
        [ff, "-hide_banner", "-loglevel", "error", "-y", "-i", tmp,
         "-af", f"loudnorm={LOUDNESS}{measured}", "-ar", str(SR), MIX_PATH],
        check=True)
    os.remove(tmp)
    print(f"mix.wav written ({n / SR:.2f}s, {stats['input_i']} LUFS -> -14 LUFS)")


if __name__ == "__main__":
    main()
