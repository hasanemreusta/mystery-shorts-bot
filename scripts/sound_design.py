"""Procedural sound design: every SFX tag is synthesized from noise and
oscillators here, so the sound bed is as hand-built as the visuals.

Moved out of the old MoviePy build_video.py unchanged in character (the
volume/harshness tuning history below still applies); the only API change is
that make_sfx() returns a mono float32 numpy array instead of a MoviePy clip.
"""
import numpy as np

SFX_SR = 44100
SFX_MASTER_VOLUME = 0.22
# 2026-09-08: was 0.35. Real feedback on the first video using layered SFX
# ([STATIC]+[GLITCH]) was that effects read as too sharp/loud and disconnected
# from the narration. Lowered across the board so the narrator stays the
# clear foreground element; see also the harshness/layering fixes below.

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


def make_sfx(sfx_tag, scene_duration):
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

    return np.clip(mix * SFX_MASTER_VOLUME, -1.0, 1.0)

