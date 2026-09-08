import json
import os
import re
import shutil
import subprocess
from functools import lru_cache

from dotenv import load_dotenv

load_dotenv(os.path.join(os.path.dirname(__file__), "..", ".env"))

# whisper shells out to a literal "ffmpeg" on PATH (unlike moviepy, which
# resolves its own binary internally), so PATH must have a working ffmpeg.
# Priority: explicit .env override -> whatever's already on PATH -> the
# ffmpeg binary imageio-ffmpeg already bundles (it's a hard dependency of
# moviepy/verify_mp4.py, so this fallback needs no extra setup).
FFMPEG_BIN = os.getenv("FFMPEG_BIN_DIR", "")
if FFMPEG_BIN and os.path.isdir(FFMPEG_BIN):
    if FFMPEG_BIN not in os.environ.get("PATH", ""):
        os.environ["PATH"] = FFMPEG_BIN + os.pathsep + os.environ["PATH"]
elif shutil.which("ffmpeg") is None:
    # imageio-ffmpeg's bundled binary isn't literally named "ffmpeg(.exe)"
    # (e.g. ffmpeg-win-x86_64-v7.1.exe), so PATH alone won't help whisper
    # find it. Hardlink it once under a canonical name and put that on PATH.
    import imageio_ffmpeg
    src = imageio_ffmpeg.get_ffmpeg_exe()
    shim_dir = os.path.join(os.path.dirname(__file__), ".ffmpeg_shim")
    shim_name = "ffmpeg.exe" if os.name == "nt" else "ffmpeg"
    shim_path = os.path.join(shim_dir, shim_name)
    if not os.path.exists(shim_path):
        os.makedirs(shim_dir, exist_ok=True)
        try:
            os.link(src, shim_path)  # hardlink: instant, no extra disk space
        except OSError:
            shutil.copy2(src, shim_path)  # cross-device fallback
    os.environ["PATH"] = shim_dir + os.pathsep + os.environ.get("PATH", "")

import numpy as np
from PIL import Image
import whisper
from moviepy import (
    ImageClip, AudioFileClip, VideoClip, TextClip, ColorClip,
    CompositeVideoClip, CompositeAudioClip, concatenate_videoclips, vfx, afx,
    AudioArrayClip,
)

DATA_PATH = os.path.join(os.path.dirname(__file__), "current_data.json")
ASSETS_DIR = os.path.join(os.path.dirname(__file__), "..", "assets")
OUTPUT_DIR = os.path.join(os.path.dirname(__file__), "..", "output")
OUTPUT_PATH = os.path.join(OUTPUT_DIR, "final_short.mp4")

W, H, FPS = 1080, 1920, 30
CROSSFADE = 0.2
TAIL_FADE = 1.5
OVERSCAN = 1.18          # motion headroom: base image rendered 18 % larger
ZOOM_RANGE = 0.14        # zoom motions travel between 1.0x and 1.14x
# Bold display font for karaoke subtitles. Defaults to Windows' bundled
# Impact; override with SUBTITLE_FONT_PATH in .env on Linux/macOS (e.g. a
# downloaded Anton/Bebas Neue/Impact-alike .ttf).
SUB_FONT = os.getenv("SUBTITLE_FONT_PATH", r"C:\Windows\Fonts\impact.ttf")
SUB_CHUNK_SIZE = 3
SUB_Y_RATIO = 0.70
SUB_FONT_SIZE = 92
SUB_MAX_WIDTH = int(W * 0.92)
SUB_WORD_GAP = 22
SUB_BOTTOM_PAD_RATIO = 0.28   # measured max overflow 0.23 + headroom

BG_MUSIC_PATH = os.path.join(ASSETS_DIR, "bg_music.mp3")
BG_MUSIC_URL = "https://incompetech.com/music/royalty-free/mp3-royaltyfree/Myst%20on%20the%20Moor.mp3"
BG_MUSIC_VOLUME = 0.1

SFX_SR = 44100
SFX_MASTER_VOLUME = 0.22
# 2026-09-08: was 0.35. Real feedback on the first video using layered SFX
# ([STATIC]+[GLITCH]) was that effects read as too sharp/loud and disconnected
# from the narration. Lowered across the board so the narrator stays the
# clear foreground element; see also the harshness/layering fixes below.

# EBU R128 targets for the finished file. -14 LUFS is what the Shorts/TikTok
# feeds normalise to, so mastering to it keeps the video at the same
# perceived volume as everything around it.
LOUDNESS_TARGET_I = -14.0     # integrated, LUFS
LOUDNESS_TARGET_TP = -1.0     # true-peak ceiling, dBTP
LOUDNESS_TARGET_LRA = 11.0    # loudness range, LU


def ensure_bg_music():
    if os.path.exists(BG_MUSIC_PATH) and os.path.getsize(BG_MUSIC_PATH) > 100 * 1024:
        return
    import urllib.request
    print(f"BGM missing, downloading: {BG_MUSIC_URL}")
    req = urllib.request.Request(BG_MUSIC_URL, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=60) as r, open(BG_MUSIC_PATH, "wb") as f:
        f.write(r.read())
    print(f"  -> saved {os.path.getsize(BG_MUSIC_PATH) // 1024} KB")


# ---------------------------------------------------------------------------
# SFX synthesis
# ---------------------------------------------------------------------------

def _bandpass(x, lo, hi):
    """FFT brick-wall band-pass."""
    spec = np.fft.rfft(x)
    freqs = np.fft.rfftfreq(len(x), 1.0 / SFX_SR)
    spec[(freqs < lo) | (freqs > hi)] = 0
    return np.fft.irfft(spec, len(x)).astype(np.float32)


def _fade_edges(x, fade_sec=0.05):
    n = min(int(fade_sec * SFX_SR), len(x) // 4)
    if n > 0:
        x[:n] *= np.linspace(0, 1, n)
        x[-n:] *= np.linspace(1, 0, n)
    return x


def _thunder(duration):
    n = int(SFX_SR * duration)
    t = np.linspace(0, duration, n, endpoint=False)
    # Deep rumble: brown noise, low-passed, long decay
    brown = np.cumsum(np.random.randn(n)).astype(np.float32)
    brown -= brown.mean()
    rumble = _bandpass(brown, 25, 220) * np.exp(-t * 1.1)
    # Sub-bass body
    sub = np.sin(2 * np.pi * 42 * t) * np.exp(-t * 1.6) * 0.5
    # Initial crack: short bright noise burst
    crack = _bandpass(np.random.randn(n).astype(np.float32), 900, 6500)
    crack *= np.exp(-t * 26.0)
    mix = rumble / (np.abs(rumble).max() + 1e-9) + sub + crack / (np.abs(crack).max() + 1e-9) * 0.55
    return mix


def _heartbeat(duration):
    n = int(SFX_SR * duration)
    audio = np.zeros(n, dtype=np.float32)
    period = 0.82  # ~73 bpm
    beat_start = 0.0
    while beat_start + 0.4 < duration:
        for offset, freq, amp in [(0.0, 58, 1.0), (0.16, 46, 0.65)]:  # lub, dub
            idx = int((beat_start + offset) * SFX_SR)
            plen = int(0.11 * SFX_SR)
            if idx + plen > n:
                continue
            pt = np.linspace(0, 1, plen)
            pulse = np.sin(2 * np.pi * freq * pt * 0.11) * np.exp(-pt * 7) * amp
            audio[idx:idx + plen] += pulse.astype(np.float32)
        beat_start += period
    return audio


def _wind(duration):
    n = int(SFX_SR * duration)
    t = np.linspace(0, duration, n, endpoint=False)
    noise = np.random.randn(n).astype(np.float32)
    body = _bandpass(noise, 120, 900)
    # Slow gusting: two offset LFOs
    lfo = 0.55 + 0.45 * np.sin(2 * np.pi * 0.22 * t) * np.sin(2 * np.pi * 0.13 * t + 1.3)
    return _fade_edges(body * lfo.astype(np.float32), 0.4)


def _creaky_door(duration):
    n = int(SFX_SR * duration)
    t = np.linspace(0, duration, n, endpoint=False)
    # Stick-slip: base tone with random-walk pitch wobble + rough harmonics
    wobble = np.cumsum(np.random.randn(n)).astype(np.float32)
    wobble = wobble / (np.abs(wobble).max() + 1e-9) * 30
    freq = 95 + 55 * (t / duration) + wobble
    phase = 2 * np.pi * np.cumsum(freq) / SFX_SR
    tone = np.sin(phase) + 0.5 * np.sin(2 * phase) + 0.25 * np.sin(3 * phase)
    grit = 1.0 + 0.35 * np.random.randn(n).astype(np.float32)
    return (tone * grit * np.exp(-t * 1.4)).astype(np.float32)


def _glitch(duration):
    n = int(SFX_SR * duration)
    audio = np.zeros(n, dtype=np.float32)
    rng = np.random.default_rng(7)
    for _ in range(6):
        start = int(rng.uniform(0, 0.45) * SFX_SR)
        blen = int(rng.uniform(0.02, 0.08) * SFX_SR)
        if start + blen > n:
            continue
        # Bit-crushed noise burst. Picking a value per SAMPLE with no
        # filtering is, acoustically, full-bandwidth white noise (every
        # sample uncorrelated = flat energy clear up to Nyquist) plus hard
        # on/off clicks at the burst edges - the single harshest sound this
        # file can make, and by far the sharpest thing in the SFX library.
        # Band-pass it and fade each burst's edges to keep the "broken
        # signal" bit-crush character without the ear-piercing top end.
        burst = rng.choice(np.array([-0.6, -0.2, 0.2, 0.6], dtype=np.float32), blen)
        burst = _bandpass(burst, 150, 4000)
        burst = _fade_edges(burst, 0.004)
        audio[start:start + blen] += burst
        # Tonal blip on top - capped below 1800Hz, comfortably under the
        # burst's own ceiling so it reads as a pitch inside the glitch
        # rather than another sharp layer stacked on it.
        bt = np.linspace(0, blen / SFX_SR, blen)
        blip = np.sin(2 * np.pi * rng.uniform(400, 1800) * bt) * 0.3
        audio[start:start + blen] += _fade_edges(blip.astype(np.float32), 0.004)
    return _fade_edges(audio, 0.02)


def _whoosh(duration):
    n = int(SFX_SR * duration)
    t = np.linspace(0, duration, n, endpoint=False)
    noise = np.random.randn(n).astype(np.float32)
    # Rising band sweep via crossfading two bands
    low = _bandpass(noise, 200, 900)
    high = _bandpass(noise, 900, 4200)
    p = t / duration
    envelope = np.sin(np.pi * np.clip(p, 0, 1)) ** 1.5
    return ((low * (1 - p) + high * p) * envelope).astype(np.float32)


def _drone(duration):
    n = int(SFX_SR * duration)
    t = np.linspace(0, duration, n, endpoint=False)
    # Detuned low sines beating against each other — ominous pedal tone
    tone = (
        np.sin(2 * np.pi * 55.0 * t)
        + np.sin(2 * np.pi * 55.7 * t) * 0.8
        + np.sin(2 * np.pi * 82.5 * t) * 0.45
        + np.sin(2 * np.pi * 110.6 * t) * 0.2
    )
    tremolo = 0.8 + 0.2 * np.sin(2 * np.pi * 0.35 * t)
    return _fade_edges((tone * tremolo).astype(np.float32), 0.6)


def _bell(duration):
    n = int(SFX_SR * duration)
    t = np.linspace(0, duration, n, endpoint=False)
    f0 = 196.0
    audio = np.zeros(n, dtype=np.float32)
    # Inharmonic partials of a struck bell, each decaying at its own rate
    for ratio, amp, decay in [(1.0, 1.0, 1.2), (2.76, 0.55, 1.9), (5.40, 0.3, 2.8), (8.93, 0.15, 4.0)]:
        audio += (np.sin(2 * np.pi * f0 * ratio * t) * amp * np.exp(-t * decay)).astype(np.float32)
    return audio


def _footsteps(duration):
    n = int(SFX_SR * duration)
    audio = np.zeros(n, dtype=np.float32)
    step_t = 0.15
    while step_t + 0.15 < duration:
        idx = int(step_t * SFX_SR)
        plen = int(0.09 * SFX_SR)
        if idx + plen > n:
            break
        thump = _bandpass(np.random.randn(plen).astype(np.float32), 40, 320)
        thump *= np.exp(-np.linspace(0, 9, plen))
        audio[idx:idx + plen] += thump / (np.abs(thump).max() + 1e-9)
        step_t += 0.48
    return audio


def _rain(duration):
    n = int(SFX_SR * duration)
    t = np.linspace(0, duration, n, endpoint=False)
    noise = np.random.randn(n).astype(np.float32)
    body = _bandpass(noise, 1000, 9000)
    # Two slow, offset LFOs give an uneven "shimmer" rather than a flat hiss
    shimmer = 0.75 + 0.25 * np.sin(2 * np.pi * 0.35 * t) * np.sin(2 * np.pi * 0.19 * t + 0.7)
    return _fade_edges(body * shimmer.astype(np.float32), 0.4)


def _static(duration):
    n = int(SFX_SR * duration)
    t = np.linspace(0, duration, n, endpoint=False)
    noise = np.random.randn(n).astype(np.float32)
    # Flatter/harsher than rain or wind on purpose — a dead channel, not
    # weather — but the top end above ~6kHz is where broadband noise reads as
    # genuinely piercing rather than "radio hiss". Capped there (was 11000).
    body = _bandpass(noise, 400, 6000)
    # Occasional brief dropouts, like a signal cutting in and out
    dropout = np.ones(n, dtype=np.float32)
    rng = np.random.default_rng(3)
    for _ in range(int(duration * 1.5)):
        start = int(rng.uniform(0, duration) * SFX_SR)
        blen = int(rng.uniform(0.02, 0.06) * SFX_SR)
        if start + blen < n:
            dropout[start:start + blen] *= 0.15
    return _fade_edges(body * dropout, 0.05)


def _ocean_waves(duration):
    n = int(SFX_SR * duration)
    t = np.linspace(0, duration, n, endpoint=False)
    noise = np.random.randn(n).astype(np.float32)
    body = _bandpass(noise, 80, 700)
    # Slow rolling sets breaking, not the faster gusting used for [WIND]
    swell = 0.5 + 0.5 * np.clip(np.sin(2 * np.pi * 0.09 * t - 0.3), -0.2, 1.0)
    return _fade_edges(body * swell.astype(np.float32), 0.6)


def _clock_tick(duration):
    n = int(SFX_SR * duration)
    audio = np.zeros(n, dtype=np.float32)
    tick_t = 0.0
    while tick_t + 0.05 < duration:
        idx = int(tick_t * SFX_SR)
        plen = int(0.045 * SFX_SR)
        if idx + plen > n:
            break
        click = _bandpass(np.random.randn(plen).astype(np.float32), 1800, 6000)
        click *= np.exp(-np.linspace(0, 16, plen))
        audio[idx:idx + plen] += click / (np.abs(click).max() + 1e-9)
        tick_t += 1.0  # one tick per second — a mounting, literal countdown
    return audio


def _murmur(duration):
    n = int(SFX_SR * duration)
    t = np.linspace(0, duration, n, endpoint=False)
    noise = np.random.randn(n).astype(np.float32)
    # Vocal formant range, irregular modulation — reads as indistinct voices
    # just out of earshot rather than any identifiable word.
    body = _bandpass(noise, 300, 3000)
    mod = (
        0.5
        + 0.3 * np.sin(2 * np.pi * 0.6 * t + 0.4)
        + 0.2 * np.sin(2 * np.pi * 1.7 * t + 1.9)
    )
    return _fade_edges(body * np.clip(mod, 0.1, 1.2).astype(np.float32), 0.3)


# (generator, is_sustained, relative_volume)
SFX_LIBRARY = {
    "[THUNDER]":     (_thunder,     False, 1.0),
    "[HEARTBEAT]":   (_heartbeat,   True,  1.0),
    "[WIND]":        (_wind,        True,  0.7),
    "[CREAKY_DOOR]": (_creaky_door, False, 0.6),
    "[GLITCH]":      (_glitch,      False, 0.5),
    "[WHOOSH]":      (_whoosh,      False, 0.9),
    "[DRONE]":       (_drone,       True,  0.55),
    "[BELL]":        (_bell,        False, 0.7),
    "[FOOTSTEPS]":   (_footsteps,   True,  0.8),
    "[RAIN]":        (_rain,        True,  0.6),
    "[STATIC]":      (_static,      True,  0.32),
    "[OCEAN_WAVES]": (_ocean_waves, True,  0.65),
    "[CLOCK_TICK]":  (_clock_tick,  True,  0.7),
    "[MURMUR]":      (_murmur,      True,  0.45),
}


def _one_sfx_layer(tag, scene_duration):
    """Generate a single tag's normalized (peak=1.0, pre-relative-volume) audio
    array plus whether it's sustained, or None if the tag isn't recognized."""
    entry = SFX_LIBRARY.get(tag)
    if entry is None:
        return None
    generator, sustained, rel_vol = entry
    duration = scene_duration if sustained else min(scene_duration, 3.0)
    audio = generator(duration)
    peak = np.max(np.abs(audio))
    if peak > 0:
        audio = audio / peak * rel_vol
    return audio, duration


def make_sfx_clip(sfx_tag, scene_duration):
    """Synthesize a scene's SFX bed from one tag or a list of tags layered
    together (e.g. `["[WIND]", "[HEARTBEAT]"]` — sustained atmosphere plus a
    rhythmic pulse). Sustained tags (wind, drone, heartbeat...) span the whole
    scene; transient ones (thunder, whoosh...) play once at scene start.

    Each layer from `_one_sfx_layer` already peaks at its own relative_volume
    (THUNDER at 1.0, DRONE at 0.55, ...). That scaling must survive untouched
    into the final mix — re-normalizing the *summed* mix to its own peak (an
    earlier version of this function did that) throws it away: every tag ends
    up hitting the exact same final peak regardless of relative_volume, since
    dividing by "whatever this mix happens to peak at" undoes any scaling that
    produced that peak in the first place. So this only ever multiplies by
    SFX_MASTER_VOLUME - it does not touch the mix's own peak. That's safe:
    layering is capped at two tags and no relative_volume exceeds 1.0, so the
    worst case (two simultaneous full-scale peaks) is still just
    2 * SFX_MASTER_VOLUME, well under clipping — the final `np.clip` is a
    defensive backstop, not something normal scenes should ever hit.
    """
    tags = sfx_tag if isinstance(sfx_tag, (list, tuple)) else [sfx_tag]
    tags = [(t or "").strip().upper() for t in tags]
    tags = [t for t in tags if t]
    if not tags:
        return None

    layers = []
    max_len = 0
    for tag in tags:
        result = _one_sfx_layer(tag, scene_duration)
        if result is None:
            continue
        audio, duration = result
        layers.append(audio)
        max_len = max(max_len, len(audio))
    if not layers:
        return None

    mix = np.zeros(max_len, dtype=np.float32)
    for audio in layers:
        mix[:len(audio)] += audio

    mix = np.clip(mix * SFX_MASTER_VOLUME, -1.0, 1.0)
    stereo = np.column_stack([mix, mix])
    return AudioArrayClip(stereo, fps=SFX_SR).with_duration(max_len / SFX_SR)


# ---------------------------------------------------------------------------
# Visuals
# ---------------------------------------------------------------------------

def _smoothstep(p):
    p = np.clip(p, 0.0, 1.0)
    return p * p * (3 - 2 * p)


def _cinematic_grade(arr, cold=False):
    """Baseline grade for every scene: gentle S-curve contrast, slight
    desaturation, cooled shadows. `cold` pushes a stronger teal cast."""
    x = arr.astype(np.float32) / 255.0
    x = np.clip((x - 0.5) * 1.12 + 0.5, 0.0, 1.0)
    gray = x.mean(axis=2, keepdims=True)
    x = x * 0.88 + gray * 0.12
    shadow = 1.0 - gray[..., 0]
    x[..., 2] = np.clip(x[..., 2] + shadow * (0.10 if cold else 0.035), 0, 1)
    x[..., 0] = np.clip(x[..., 0] - shadow * (0.06 if cold else 0.02), 0, 1)
    if cold:
        x[..., 1] = np.clip(x[..., 1] + shadow * 0.03, 0, 1)
    return (x * 255.0).astype(np.uint8)


def make_scene_clip(img_path, duration, motion_tag="[ZOOM_IN]", filter_tag="[NONE]"):
    """Video clip with eased camera motion, color grade and visual filter."""
    ftag = (filter_tag or "[NONE]").strip().upper()
    mtag = (motion_tag or "[ZOOM_IN]").strip().upper()

    # Oversized base gives crop headroom for pans/shake without stretching
    bw, bh = int(W * OVERSCAN), int(H * OVERSCAN)
    base = np.array(Image.open(img_path).convert("RGB").resize((bw, bh), Image.LANCZOS))
    base = _cinematic_grade(base, cold=(ftag == "[COLD]"))
    base_img = Image.fromarray(base)
    max_dx, max_dy = bw - W, bh - H

    vignette_mask = None
    if ftag == "[VIGNETTE]":
        y_idx, x_idx = np.ogrid[:H, :W]
        cx, cy = W / 2.0, H / 2.0
        dist = np.sqrt(((x_idx - cx) / (W * 0.5)) ** 2 + ((y_idx - cy) / (H * 0.5)) ** 2)
        vignette_mask = np.clip(1.0 - (dist - 0.45) * 1.6, 0.0, 1.0)[:, :, np.newaxis]
        vignette_mask = vignette_mask.astype(np.float32)

    def make_frame(t):
        progress = _smoothstep(t / max(duration, 1e-6))

        if mtag == "[PAN_RIGHT]":
            left, top = int(max_dx * progress), max_dy // 2
            frame = base_img.crop((left, top, left + W, top + H))
        elif mtag == "[PAN_LEFT]":
            left, top = int(max_dx * (1 - progress)), max_dy // 2
            frame = base_img.crop((left, top, left + W, top + H))
        elif mtag == "[TILT_DOWN]":
            left, top = max_dx // 2, int(max_dy * progress)
            frame = base_img.crop((left, top, left + W, top + H))
        elif mtag == "[SHAKE]":
            # Handheld unease: layered incommensurate sines ≈ organic jitter
            dx = 7 * np.sin(2 * np.pi * 1.7 * t) + 4 * np.sin(2 * np.pi * 4.3 * t + 1.1)
            dy = 6 * np.sin(2 * np.pi * 2.1 * t + 0.5) + 4 * np.sin(2 * np.pi * 3.7 * t)
            left = int(np.clip(max_dx / 2 + dx, 0, max_dx))
            top = int(np.clip(max_dy / 2 + dy, 0, max_dy))
            frame = base_img.crop((left, top, left + W, top + H))
        else:
            # [ZOOM_IN] / [ZOOM_OUT] — eased Ken Burns
            z_p = progress if mtag != "[ZOOM_OUT]" else 1.0 - progress
            z = 1.0 + ZOOM_RANGE * z_p
            cw, ch = int(bw / z), int(bh / z)
            left, top = (bw - cw) // 2, (bh - ch) // 2
            frame = base_img.crop((left, top, left + cw, top + ch)).resize((W, H), Image.LANCZOS)

        if frame.size != (W, H):
            frame = frame.resize((W, H), Image.LANCZOS)
        arr = np.array(frame, dtype=np.float32)

        if ftag == "[VIGNETTE]" and vignette_mask is not None:
            arr *= vignette_mask
        elif ftag == "[FILM_GRAIN]":
            noise = np.random.uniform(-18.0, 18.0, arr.shape).astype(np.float32)
            arr += noise

        return np.clip(arr, 0, 255).astype(np.uint8)

    return VideoClip(make_frame, duration=duration).with_fps(FPS)


# ---------------------------------------------------------------------------
# Subtitles — karaoke style (chunk in white, active word lights up yellow)
# ---------------------------------------------------------------------------

def _render_word(token, font_size, color):
    # MoviePy sizes the canvas from its own text-bbox estimate, which runs
    # short vertically: measured across font sizes 48-92, glyph+stroke ink
    # overflows the bottom of that box by a consistent ~0.23 * font_size, so
    # a fixed margin silently clips the bottom of the letters. Pad the bottom
    # proportionally instead. Only the bottom grows, so the text's on-screen
    # baseline is unchanged.
    bottom_pad = int(font_size * SUB_BOTTOM_PAD_RATIO) + 1
    return TextClip(
        font=SUB_FONT,
        text=token,
        font_size=font_size,
        color=color,
        stroke_color="black",
        stroke_width=4,
        margin=(8, 12, 8, bottom_pad),
    )


def _karaoke_chunk(chunk, scene_start):
    """One subtitle chunk laid out word-by-word so the currently spoken
    word can be highlighted. Returns a list of TextClips."""
    tokens = [tok.upper() for tok, _, _ in chunk]
    chunk_start = scene_start + chunk[0][1]
    chunk_end = scene_start + chunk[-1][2]
    if chunk_end <= chunk_start:
        return []

    font_size = SUB_FONT_SIZE
    white = [_render_word(tok, font_size, "white") for tok in tokens]
    total_w = sum(c.w for c in white) + SUB_WORD_GAP * (len(white) - 1)
    if total_w > SUB_MAX_WIDTH:
        font_size = max(48, int(font_size * SUB_MAX_WIDTH / total_w))
        white = [_render_word(tok, font_size, "white") for tok in tokens]
        total_w = sum(c.w for c in white) + SUB_WORD_GAP * (len(white) - 1)

    y_pos = int(H * SUB_Y_RATIO)
    x = (W - total_w) // 2
    clips = []
    for i, (clip, (_, w_start, w_end)) in enumerate(zip(white, chunk)):
        pos = (x, y_pos)
        clips.append(
            clip.with_start(chunk_start)
                .with_duration(chunk_end - chunk_start)
                .with_position(pos)
        )
        # Highlight: hold until the next word starts so there is no flicker
        hi_start = scene_start + w_start
        hi_end = scene_start + (chunk[i + 1][1] if i + 1 < len(chunk) else w_end)
        if hi_end > hi_start:
            clips.append(
                _render_word(tokens[i], font_size, "yellow")
                .with_start(hi_start)
                .with_duration(hi_end - hi_start)
                .with_position(pos)
            )
        x += clip.w + SUB_WORD_GAP
    return clips


@lru_cache(maxsize=1024)
def _word_width(token, font_size):
    """Rendered width of a single subtitle word. Cached: laying out chunks
    needs every word measured, and rendering a TextClip is not cheap."""
    return _render_word(token, font_size, "white").w


def _group_words_by_width(words):
    """Group consecutive words into chunks that fit one line at full size.

    Chunking by a fixed word count meant three long words overflowed the
    line and got scaled down to fit: across recent videos that pushed 21
    chunks to 74-83px while neighbouring chunks stayed at 92px, so subtitle
    size visibly jumped around mid-sentence. Grouping by measured width
    keeps every chunk at SUB_FONT_SIZE instead, with SUB_CHUNK_SIZE now
    just an upper bound so chunks still turn over at a readable pace.
    """
    groups, current, width = [], [], 0
    for word in words:
        w = _word_width(word[0].upper(), SUB_FONT_SIZE)
        extra = w if not current else w + SUB_WORD_GAP
        too_wide = width + extra > SUB_MAX_WIDTH
        if current and (too_wide or len(current) >= SUB_CHUNK_SIZE):
            groups.append(current)
            current, width = [word], w
        else:
            current.append(word)
            width += extra
    if current:
        groups.append(current)
    return groups


def subtitle_clips(audio_path, scene_start, scene_duration, model):
    result = model.transcribe(audio_path, word_timestamps=True, fp16=False, language="en")
    words = []
    for seg in result.get("segments", []):
        for w in seg.get("words", []):
            token = w["word"].strip()
            if not token:
                continue
            words.append((
                token,
                max(0.0, float(w["start"])),
                min(scene_duration, float(w["end"])),
            ))

    clips = []
    for group in _group_words_by_width(words):
        clips.extend(_karaoke_chunk(group, scene_start))
    return clips


# ---------------------------------------------------------------------------
# Loudness
# ---------------------------------------------------------------------------

def _ffmpeg_exe():
    exe = shutil.which("ffmpeg")
    if exe:
        return exe
    import imageio_ffmpeg
    return imageio_ffmpeg.get_ffmpeg_exe()


def normalize_loudness(path):
    """Two-pass EBU R128 normalisation of the finished file to LOUDNESS_TARGET_I.

    Left alone, the mix lands near -19 LUFS. Shorts feeds normalise to about
    -14 LUFS and only ever turn *loud* uploads down -- a quiet upload stays
    quiet, so it plays back noticeably softer than everything around it. Two
    passes because a single pass only predicts the correction; measuring
    first lets the second pass hit the target. Video is stream-copied, so
    this only re-encodes audio and never touches image quality.

    Returns True if the file was normalised; on any failure the original
    render is left untouched (never leave the pipeline without an output).
    """
    ffmpeg = _ffmpeg_exe()
    common = (f"I={LOUDNESS_TARGET_I}:TP={LOUDNESS_TARGET_TP}"
              f":LRA={LOUDNESS_TARGET_LRA}")

    print("Measuring loudness...")
    probe = subprocess.run(
        [ffmpeg, "-hide_banner", "-nostats", "-i", path,
         "-af", f"loudnorm={common}:print_format=json", "-f", "null", "-"],
        capture_output=True, text=True,
    )
    stats = None
    for block in re.findall(r"\{[^{}]*\}", probe.stderr):
        if '"input_i"' in block:
            try:
                stats = json.loads(block)
            except json.JSONDecodeError:
                pass
    if stats is None:
        print("  !! loudness analysis failed; leaving audio as rendered")
        return False

    measured = (f":measured_I={stats['input_i']}"
                f":measured_TP={stats['input_tp']}"
                f":measured_LRA={stats['input_lra']}"
                f":measured_thresh={stats['input_thresh']}"
                f":offset={stats['target_offset']}:linear=true")
    print(f"  measured {stats['input_i']} LUFS -> target {LOUDNESS_TARGET_I} LUFS")

    tmp = path + ".norm.mp4"
    applied = subprocess.run(
        [ffmpeg, "-hide_banner", "-nostats", "-y", "-i", path,
         "-af", f"loudnorm={common}{measured}",
         "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", tmp],
        capture_output=True, text=True,
    )
    if applied.returncode != 0 or not os.path.exists(tmp):
        print(f"  !! loudness pass failed; keeping original\n{applied.stderr[-400:]}")
        if os.path.exists(tmp):
            os.remove(tmp)
        return False

    os.replace(tmp, path)
    print("  loudness normalised.")
    return True


# ---------------------------------------------------------------------------
# Build
# ---------------------------------------------------------------------------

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

        motion_tag = scene.get("camera_motion", "[ZOOM_IN]")
        filter_tag = scene.get("visual_filter", "[NONE]")
        sfx_tag = scene.get("sfx_tag", "")
        sfx_label = "+".join(sfx_tag) if isinstance(sfx_tag, (list, tuple)) else sfx_tag

        tts_audio = AudioFileClip(audio_path)
        duration = tts_audio.duration
        print(f"[{sid}/{len(data['scenes'])}] {duration:.2f}s | motion={motion_tag} filter={filter_tag} sfx={sfx_label}")

        video = make_scene_clip(img_path, duration, motion_tag, filter_tag)

        sfx = make_sfx_clip(sfx_tag, duration)
        if sfx is not None:
            scene_audio = CompositeAudioClip([tts_audio, sfx.with_start(0)])
        else:
            scene_audio = tts_audio

        video = video.with_audio(scene_audio)

        if sid > 1:
            video = video.with_effects([vfx.CrossFadeIn(CROSSFADE)])
        scene_videos.append(video)

        print(f"    Transcribing for subtitles...")
        all_subs.extend(subtitle_clips(audio_path, cursor, duration, model))
        cursor += duration - (CROSSFADE if sid > 1 else 0)

    print(f"\nCompositing {len(scene_videos)} scenes + {len(all_subs)} subtitle clips...")
    base_track = concatenate_videoclips(scene_videos, method="compose", padding=-CROSSFADE)

    tail = ColorClip(size=(W, H), color=(0, 0, 0), duration=TAIL_FADE).with_fps(FPS)
    full_base = concatenate_videoclips([base_track, tail], method="compose")

    final = CompositeVideoClip([full_base, *all_subs], size=(W, H)).with_duration(
        full_base.duration
    )

    ensure_bg_music()
    narration = final.audio
    bgm = AudioFileClip(BG_MUSIC_PATH).with_effects([
        afx.MultiplyVolume(BG_MUSIC_VOLUME),
        afx.AudioLoop(duration=final.duration),
        afx.AudioFadeIn(1.0),
        afx.AudioFadeOut(TAIL_FADE),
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

    normalize_loudness(OUTPUT_PATH)
    print(f"\nDone: {OUTPUT_PATH}")


if __name__ == "__main__":
    build()
