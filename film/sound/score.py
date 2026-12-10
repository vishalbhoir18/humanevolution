"""Original score and sound design for the intro, synthesised from scratch
(no samples, no licences to worry about).  48 kHz stereo WAV, timed to
film/timeline.py.

    python film/sound/score.py          # writes film/sound/score.wav (+ stems/)

The arc, cue by cue:
  0-8   strata     sub drone, wind, two heartbeats in the dark
  8-16  forest     birds and insects, D-minor pad, a soft pulse
  16-23 savanna    pad opens to B-flat major, warm wind, footsteps in time with the walk
  23-27 prints     an impact on the cut, ash hiss, one high sustained note;
                   fire crackle starts a second early (J-cut)
  27-36 fire       crackle, stone knapping, low drums gathering
  36-42 portraits  a drum hit and brass stab on every cut
  42-47 tree       riser, string ostinato, everything climbing
  47.0  ---------  silence
  47.6  face       heartbeat, a breath, a reversed swell
  49.5  title      the braam: low brass, sub drop, long tail
  53-60 end card   resolve to D major, a simple four-note motif, fade
"""
import os
import sys
import wave

import numpy as np
from scipy import signal

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import timeline  # noqa: E402

SR = 48000
DUR = timeline.DURATION + 1.0
N = int(SR * DUR)
RNG = np.random.default_rng(1977)
C = timeline.CUES


def t_axis(n):
    return np.arange(n) / SR


def note(name):
    names = {"C": 0, "C#": 1, "Db": 1, "D": 2, "D#": 3, "Eb": 3, "E": 4, "F": 5, "F#": 6, "Gb": 6, "G": 7,
             "G#": 8, "Ab": 8, "A": 9, "A#": 10, "Bb": 10, "B": 11}
    p, o = name[:-1], int(name[-1])
    return 440.0 * 2 ** ((names[p] + 12 * (o + 1) - 69) / 12)


class Bus:
    """A stereo stem."""

    def __init__(self, name):
        self.name = name
        self.x = np.zeros((N, 2))

    def add(self, start, sig, gain=1.0, pan=0.0):
        sig = np.asarray(sig)
        if sig.ndim == 1:
            l, r = np.cos((pan + 1) * np.pi / 4), np.sin((pan + 1) * np.pi / 4)
            sig = np.stack([sig * l, sig * r], 1) * np.sqrt(2)
        i = int(start * SR)
        if i >= N:
            return
        j = min(N, i + len(sig))
        if i < 0:
            sig, i = sig[-i:], 0
        self.x[i:j] += sig[: j - i] * gain


def env(n, a, d, s=1.0, r=None, curve=2.0):
    """Attack (s), decay (s) to sustain level, release over the last r seconds."""
    t = t_axis(n)
    e = np.ones(n)
    a = max(a, 1e-4)
    e = np.where(t < a, (t / a) ** (1 / curve), e)
    if d:
        e = np.where(t >= a, s + (1 - s) * np.exp(-(t - a) / d), e)
    if r:
        tr = t[-1] - r
        e = e * np.where(t > tr, np.clip(1 - (t - tr) / r, 0, 1) ** curve, 1)
    return e


def lowpass(x, fc, order=2):
    b, a = signal.butter(order, min(fc, SR * 0.45) / (SR / 2), "low")
    return signal.lfilter(b, a, x, axis=0)


def highpass(x, fc, order=2):
    b, a = signal.butter(order, fc / (SR / 2), "high")
    return signal.lfilter(b, a, x, axis=0)


def bandpass(x, lo, hi, order=2):
    b, a = signal.butter(order, [lo / (SR / 2), min(hi, SR * 0.45) / (SR / 2)], "band")
    return signal.lfilter(b, a, x, axis=0)


def sweep_filter(x, f0, f1, kind="low", steps=64):
    """Time-varying low/high-pass in blocks (cheap and good enough)."""
    out = np.zeros_like(x)
    edges = np.linspace(0, len(x), steps + 1).astype(int)
    zi = None
    for k in range(steps):
        fc = f0 * (f1 / f0) ** (k / max(steps - 1, 1))
        b, a = signal.butter(2, min(fc, SR * 0.45) / (SR / 2), kind)
        seg = x[edges[k]:edges[k + 1]]
        if zi is None or zi.shape[0] != max(len(a), len(b)) - 1:
            zi = signal.lfilter_zi(b, a) * (seg[0] if len(seg) else 0)
        out[edges[k]:edges[k + 1]], zi = signal.lfilter(b, a, seg, zi=zi)
    return out


def noise(n, color="white"):
    w = RNG.standard_normal(n)
    if color == "pink":
        f = np.fft.rfftfreq(n, 1 / SR)
        s = np.fft.rfft(w) / np.sqrt(np.maximum(f, 10))
        w = np.fft.irfft(s, n)
    elif color == "brown":
        w = np.cumsum(w)
        w = highpass(w, 15)
    return w / (np.abs(w).max() + 1e-9)


def saw(f, n, detune=0.0, phase=None):
    t = t_axis(n)
    ph = RNG.random() if phase is None else phase
    return 2 * ((f * (1 + detune) * t + ph) % 1.0) - 1


def supersaw(f, n, voices=7, spread=0.012):
    out = np.zeros(n)
    for v in range(voices):
        d = spread * (v - (voices - 1) / 2) / ((voices - 1) / 2)
        out += saw(f, n, d)
    return out / voices


def sine(f, n, phase=0.0):
    return np.sin(2 * np.pi * f * t_axis(n) + phase)


def pad(freqs, dur, attack=2.0, release=2.5, bright=900, width=0.6):
    n = int(dur * SR)
    L = sum(supersaw(f, n) for f in freqs) / len(freqs)
    R = sum(supersaw(f * 1.002, n) for f in freqs) / len(freqs)
    st = np.stack([L, R], 1)
    st = lowpass(st, bright, 2)
    st = st * env(n, attack, 0, 1, release)[:, None]
    mid = st.mean(1, keepdims=True)
    return mid + (st - mid) * width


def heartbeat(strength=1.0):
    n = int(0.35 * SR)
    t = t_axis(n)
    f = 48 + 30 * np.exp(-t * 25)
    x = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 14)
    x += lowpass(noise(n), 300) * np.exp(-t * 40) * 0.3
    return x * strength


def drum(f0=70, decay=0.6, click=0.4, n_s=1.6):
    """Taiko-like: pitch-dropping body + skin noise."""
    n = int(n_s * SR)
    t = t_axis(n)
    f = f0 * (1 + 1.6 * np.exp(-t * 18))
    body = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t / decay * 3)
    skin = bandpass(noise(n), 200, 2500) * np.exp(-t * 30) * click
    return np.tanh((body + skin) * 1.6)


def whoosh(dur=1.0, f0=300, f1=4000, peak=0.6):
    n = int(dur * SR)
    x = noise(n, "pink")
    x = sweep_filter(x, f0, f1, "low")
    t = t_axis(n) / dur
    e = np.where(t < peak, (t / peak) ** 2, np.exp(-(t - peak) / (1 - peak) * 4))
    return x * e


def impact(n_s=3.0, f0=42):
    n = int(n_s * SR)
    t = t_axis(n)
    f = f0 * (1 + 2.5 * np.exp(-t * 9))
    sub = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 1.6)
    hit = lowpass(noise(n), 1800) * np.exp(-t * 9)
    return np.tanh((sub * 1.4 + hit * 0.8) * 1.4)


def braam(n_s=4.2):
    """Low brass blast: stacked detuned saws, filter snaps open then closes,
    a little drive, plus a sub drop."""
    n = int(n_s * SR)
    t = t_axis(n)
    tones = [note("D1"), note("D2"), note("A2"), note("D3"), note("F3")]
    x = sum(supersaw(f, n, 9, 0.02) * g for f, g in zip(tones, (1.0, 0.9, 0.7, 0.45, 0.3)))
    fc = 180 + 2600 * np.exp(-t * 2.2) * (1 - np.exp(-t * 60))
    out = np.zeros(n)
    blocks = np.linspace(0, n, 120).astype(int)
    zi = None
    for k in range(len(blocks) - 1):
        b, a = signal.butter(2, fc[blocks[k]] / (SR / 2), "low")
        if zi is None:
            zi = signal.lfilter_zi(b, a) * 0
        out[blocks[k]:blocks[k + 1]], zi = signal.lfilter(b, a, x[blocks[k]:blocks[k + 1]], zi=zi)
    out = np.tanh(out * 2.2) * env(n, 0.012, 1.6, 0.35, 1.2)
    sub = sine(note("D1") / 2, n) * np.exp(-t * 0.9) * env(n, 0.01, 0, 1, 0.8)
    return out * 0.8 + sub * 0.7


def chirp_bird(n_s=0.25, f0=3200, f1=5200):
    n = int(n_s * SR)
    t = t_axis(n)
    f = f0 + (f1 - f0) * (t / n_s) ** 0.7 + 300 * np.sin(2 * np.pi * 28 * t)
    return np.sin(2 * np.pi * np.cumsum(f) / SR) * np.sin(np.pi * t / n_s) ** 2


def knap(bright=1.0):
    n = int(0.5 * SR)
    t = t_axis(n)
    click = highpass(noise(n), 1500) * np.exp(-t * 120)
    ring = sum(np.sin(2 * np.pi * f * t) * np.exp(-t * d) for f, d in ((2350, 38), (3710, 45), (5180, 60)))
    return click * 0.9 + ring * 0.25 * bright


def crackle(n_s, density=40):
    n = int(n_s * SR)
    x = np.zeros(n)
    k = RNG.poisson(density * n_s)
    pos = RNG.integers(0, n - 2000, k)
    for p in pos:
        L = RNG.integers(80, 900)
        x[p:p + L] += highpass(RNG.standard_normal(L), 900) * np.exp(-np.arange(L) / (L / 5)) * RNG.uniform(0.2, 1)
    bed = lowpass(noise(n, "brown"), 400) * 0.25
    return x * 0.6 + bed


def footstep():
    n = int(0.22 * SR)
    t = t_axis(n)
    thud = np.sin(2 * np.pi * 70 * t) * np.exp(-t * 35)
    grit = bandpass(noise(n), 500, 4000) * np.exp(-t * 30) * 0.5
    return thud * 0.6 + grit


def piano(f, n_s=3.0):
    n = int(n_s * SR)
    t = t_axis(n)
    x = sum(np.sin(2 * np.pi * f * h * t) * np.exp(-t * (1.2 + h * 0.9)) / h for h in (1, 2, 3, 4, 5))
    return x * env(n, 0.004, 0, 1, 0.3)


def reverb(x, seconds=2.8, predelay=0.02, damp=6000):
    n = int(seconds * SR)
    t = t_axis(n)
    ir = np.stack([RNG.standard_normal(n), RNG.standard_normal(n)], 1) * np.exp(-t * 6.9 / seconds)[:, None]
    ir = lowpass(ir, damp)
    ir[: int(predelay * SR)] = 0
    ir /= np.sqrt((ir ** 2).sum(0))
    return np.stack([signal.fftconvolve(x[:, c], ir[:, c])[: len(x)] for c in range(2)], 1)


def seg(a, b):
    return slice(int(a * SR), int(b * SR))


def compose():
    amb, music, sfx, hits = Bus("ambience"), Bus("music"), Bus("sfx"), Bus("hits")

    # ---- S1 strata: darkness, sub drone, wind, heartbeat
    n = int(9 * SR)
    drone = sine(note("D1"), n) * 0.5 + sine(note("D2"), n) * 0.25 + lowpass(noise(n, "brown"), 120) * 0.5
    music.add(0.0, drone * env(n, 2.5, 0, 1, 1.5), 0.3)
    wind = sweep_filter(noise(int(9 * SR), "pink"), 300, 900) * env(int(9 * SR), 3, 0, 1, 1.5)
    amb.add(0.0, np.stack([wind, np.roll(wind, 2400)], 1), 0.18)
    for i, tb in enumerate(C["heartbeats"][:4]):
        hits.add(tb, heartbeat(1.0 if i % 2 == 0 else 0.7), 0.9)

    # ---- S2 forest: birds, insects, D minor pad, soft pulse
    n = int(9 * SR)
    music.add(7.8, pad([note("D3"), note("F3"), note("A3"), note("D4")], 9.0, 2.5, 2.0, 1100), 0.34)
    ins = bandpass(noise(n), 4500, 7000) * (0.5 + 0.5 * np.sin(2 * np.pi * 22 * t_axis(n))) * env(n, 1.5, 0, 1, 1.5)
    amb.add(8.0, ins, 0.05, pan=0.3)
    for k in range(14):
        tb = 8.5 + RNG.random() * 7.0
        for j in range(RNG.integers(1, 4)):
            amb.add(tb + j * 0.18, chirp_bird(0.12 + 0.1 * RNG.random(), 2600 + 1500 * RNG.random(),
                                              4000 + 2500 * RNG.random()), 0.05, pan=RNG.uniform(-0.8, 0.8))
    for tb in np.arange(8.0, 16.0, 1.0):
        music.add(tb, drum(55, 0.35, 0.1, 0.8), 0.17)
    rustle = bandpass(noise(int(8 * SR)), 1500, 6000) * np.abs(lowpass(noise(int(8 * SR)), 3)) * 3
    amb.add(8.0, rustle, 0.05, pan=-0.3)

    # ---- S3 savanna: opens to B-flat major, warm wind, footsteps
    music.add(15.6, pad([note("Bb2"), note("D3"), note("F3"), note("Bb3"), note("D4")], 8.5, 1.6, 2.4, 1500), 0.36)
    n = int(8 * SR)
    music.add(15.8, sine(note("Bb1"), n) * env(n, 1.5, 0, 1, 2.0), 0.25)
    w2 = sweep_filter(noise(n, "pink"), 500, 1400) * env(n, 1.5, 0, 1, 1.5)
    amb.add(15.8, np.stack([w2, np.roll(w2, 3000)], 1), 0.22)
    step = 25.6 / 24 / 2                               # half the walk cycle
    tb = C["footsteps_start"]
    while tb < 22.8:
        sfx.add(tb, footstep(), 0.25)
        tb += step
    # a long melodic line over the savanna (horn-like)
    for f, a, d in ((note("F4"), 17.2, 2.0), (note("D4"), 19.2, 1.5), (note("Bb3"), 20.7, 2.3)):
        n = int(d * SR)
        h = lowpass(supersaw(f, n, 5, 0.006), 1400) * env(n, 0.5, 0, 1, 0.8)
        music.add(a, h, 0.12, pan=-0.15)

    # ---- S4 prints: impact on the cut, ash hiss, a single high note
    hits.add(23.0, impact(3.0, 40), 0.6)
    n = int(4.2 * SR)
    amb.add(23.0, highpass(noise(n), 5000) * env(n, 0.8, 0, 1, 1.0), 0.04)
    music.add(23.2, sine(note("A5"), n) * (1 + 0.004 * sine(5.0, n)) * env(n, 1.0, 0, 1, 1.4), 0.06)
    music.add(23.0, pad([note("D3"), note("A3")], 4.2, 0.6, 1.5, 600), 0.2)

    # ---- S5 fire (J-cut: crackle starts at 26.0)
    n = int(10.4 * SR)
    cr = crackle(10.4)
    amb.add(26.0, np.stack([cr, np.roll(cr, 1500)], 1) * env(n, 0.8, 0, 1, 0.8)[:, None], 0.32)
    for i, tb in enumerate(C["knaps"]):
        sfx.add(tb, knap(0.7 + 0.3 * RNG.random()), 0.32, pan=-0.3)
    for i, tb in enumerate(np.arange(28.0, 36.0, 1.0)):
        g = 0.18 + 0.05 * i
        music.add(tb, drum(62, 0.5, 0.3), g)
        if i >= 4:
            music.add(tb + 0.5, drum(90, 0.25, 0.4, 0.6), g * 0.5)
    music.add(27.0, pad([note("D2"), note("A2"), note("D3"), note("F3")], 9.5, 3.0, 1.0, 700), 0.32)
    for tb in C["whooshes"]:
        sfx.add(tb - 0.6, whoosh(1.0), 0.22)

    # ---- S6 portraits: hit + brass stab on every cut
    for i, tb in enumerate(C["montage_hits"]):
        hits.add(tb, drum(48, 0.9, 0.5, 2.0), 0.6)
        n = int(1.2 * SR)
        chord = [note("D2"), note("A2"), note("D3")] if i % 2 == 0 else [note("C2"), note("G2"), note("C3")]
        stab = lowpass(sum(supersaw(f, n, 7, 0.015) for f in chord) / 3, 1600) * env(n, 0.01, 0.35, 0.2, 0.5)
        music.add(tb, np.tanh(stab * 2), 0.28)
    n = int(6.2 * SR)
    tick = np.zeros(n)
    for k in range(int(6.2 / 0.25)):
        i0 = int(k * 0.25 * SR)
        L = int(0.05 * SR)
        tick[i0:i0 + L] += highpass(RNG.standard_normal(L), 3000) * np.exp(-np.arange(L) / 300)
    music.add(36.0, tick, 0.05)

    # ---- S7 tree: riser and string ostinato, 42 -> 47
    a, b = C["riser"]
    n = int((b - a) * SR)
    tt = t_axis(n)
    rise = sweep_filter(noise(n, "pink"), 200, 9000) * (tt / tt[-1]) ** 2
    f = 120 * 2 ** (tt / tt[-1] * 3)
    tone = np.sin(2 * np.pi * np.cumsum(f) / SR) * (tt / tt[-1]) ** 2
    music.add(a, rise * 0.8 + tone * 0.25, 0.4)
    seq = [note(x) for x in ("D3", "F3", "A3", "D4", "A3", "F3")]
    k, tb = 0, a
    while tb < b - 0.1:
        n = int(0.24 * SR)
        s = lowpass(supersaw(seq[k % len(seq)] * (2 if tb > a + 2.5 else 1), n, 5, 0.008), 2500) * env(n, 0.01, 0.12, 0.3, 0.06)
        music.add(tb, s, 0.10 + 0.1 * (tb - a) / (b - a), pan=0.3 if k % 2 else -0.3)
        tb += 0.25
        k += 1
    music.add(a, pad([note("D2"), note("A2"), note("D3"), note("E3"), note("A3")], b - a, 3.5, 0.05, 2200), 0.35)
    for tb in np.arange(a, b, 0.5):
        music.add(tb, drum(60, 0.3, 0.35, 0.6), 0.10 + 0.25 * (tb - a) / (b - a))

    # ---- S8 face: heartbeat, breath, reversed swell into the title
    for i, tb in enumerate(C["heartbeats"][4:]):
        hits.add(tb, heartbeat(1.0 if i % 2 == 0 else 0.7), 0.95)
    n = int(1.6 * SR)
    breath = bandpass(noise(n), 400, 2500) * np.sin(np.pi * t_axis(n) / 1.6) ** 2
    sfx.add(47.9, breath, 0.06)
    n = int(1.4 * SR)
    rev = highpass(noise(n), 2000) * (t_axis(n) / 1.4) ** 3
    sfx.add(C["braam"] - 1.4, rev, 0.25)

    # ---- S9 title: braam + impact
    hits.add(C["braam"], braam(), 0.75)
    hits.add(C["braam"], impact(4.0, 36), 0.55)

    # ---- S10 end card: resolve to D major, a four-note motif, fade
    r = C["resolve"]
    music.add(r - 0.2, pad([note("D3"), note("F#3"), note("A3"), note("D4"), note("A4")], 7.2, 2.0, 3.0, 1600), 0.2)
    n = int(7.0 * SR)
    music.add(r, sine(note("D2"), n) * env(n, 1.5, 0, 1, 3.0), 0.22)
    for f, tb in ((note("A4"), r + 0.6), (note("F#4"), r + 1.3), (note("D4"), r + 2.0), (note("A4"), r + 3.6),
                  (note("D5"), r + 4.4)):
        music.add(tb, piano(f, 3.2), 0.16, pan=0.1)
    return [amb, music, sfx, hits]


def master(buses):
    mix = np.zeros((N, 2))
    sends = {"ambience": 0.25, "music": 0.35, "sfx": 0.2, "hits": 0.3}
    gains = {"ambience": 1.0, "music": 1.0, "sfx": 1.0, "hits": 1.0}
    wet = np.zeros((N, 2))
    for b in buses:
        mix += b.x * gains[b.name]
        wet += b.x * sends[b.name]
    mix += reverb(wet, 3.2) * 0.9
    # the silent beat before the face, and a clean fade at the very end
    s0, s1 = C["silence"]
    i0, i1 = int(s0 * SR), int(s1 * SR)
    ramp = int(0.03 * SR)
    mix[i0 - ramp:i0] *= np.linspace(1, 0, ramp)[:, None]
    mix[i0:i1] = 0
    end = int((timeline.DURATION - 1.8) * SR)
    mix[end:] *= np.linspace(1, 0, N - end)[:, None] ** 2
    mix = highpass(mix, 22)
    # gentle glue, then bring the whole film to the loudness YouTube and
    # Instagram normalise to, with a limiter holding the true peak below -1 dBTP
    mix = np.tanh(mix * 0.9) / np.tanh(0.9)
    for _ in range(3):
        mix *= 10 ** ((TARGET_LUFS - loudness(mix)) / 20)
        mix = limit(mix, CEILING_DB)
    return mix[: int(timeline.DURATION * SR)]


TARGET_LUFS = -14.0      # integrated loudness, ITU-R BS.1770 / EBU R128
CEILING_DB = -1.3        # true-peak ceiling (dBTP); a little under -1 for AAC


def loudness(x):
    """Integrated loudness in LUFS (ITU-R BS.1770-4, 48 kHz K-weighting)."""
    k1 = ([1.53512485958697, -2.69169618940638, 1.19839281085285], [1, -1.69065929318241, 0.73248077421585])
    k2 = ([1.0, -2.0, 1.0], [1, -1.99004745483398, 0.99007225036621])
    y = signal.lfilter(*k2, signal.lfilter(*k1, x, axis=0), axis=0)
    blk, hop = int(0.4 * SR), int(0.1 * SR)
    ms = np.array([(y[i:i + blk] ** 2).mean(axis=0).sum() for i in range(0, len(y) - blk, hop)])
    lk = -0.691 + 10 * np.log10(ms + 1e-12)
    g = ms[lk > -70]
    rel = -0.691 + 10 * np.log10(g.mean()) - 10
    return -0.691 + 10 * np.log10(ms[lk > max(-70, rel)].mean())


def limit(x, ceiling_db, look=0.004, release=0.12):
    """Look-ahead true-peak limiter, stereo-linked: gain never lets the signal
    exceed the ceiling, ramps in over the look-ahead window and recovers over
    `release`."""
    from scipy.ndimage import minimum_filter1d
    c = 10 ** (ceiling_db / 20)
    la = int(look * SR)
    # true peak: measure on a 4x oversampled copy, so peaks between samples count
    up = np.abs(signal.resample_poly(x, 4, 1, axis=0)).max(axis=1)
    peak = np.maximum(np.abs(x).max(axis=1), up[: 4 * len(x)].reshape(-1, 4).max(axis=1))
    need = np.minimum(1.0, c / np.maximum(peak, 1e-9))
    # hold the lowest gain over twice the look-ahead, then smooth over the
    # look-ahead: the gain ramps down before each peak and is fully down on it
    g = minimum_filter1d(need, 4 * la + 1)
    w = np.hanning(2 * la + 3)[1:-1]
    g = signal.fftconvolve(np.pad(g, la, mode="edge"), w / w.sum(), mode="valid")
    # release: a one-pole recovery towards unity, but never above what is needed
    a = np.exp(-1 / (release * SR))
    out = np.empty_like(g)
    cur = 1.0
    for i, v in enumerate(g):
        cur = v if v < cur else a * cur + (1 - a) * v
        out[i] = cur
    return x * out[:, None]


def write_wav(path, x):
    x16 = (np.clip(x, -1, 1) * 32767).astype("<i2")
    with wave.open(path, "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(x16.tobytes())


def main():
    buses = compose()
    mix = master(buses)
    out = os.path.join(HERE, "score.wav")
    write_wav(out, mix)
    stems = os.path.join(HERE, "stems")
    os.makedirs(stems, exist_ok=True)
    for b in buses:
        x = b.x[: len(mix)]
        write_wav(os.path.join(stems, b.name + ".wav"), x / (np.abs(x).max() + 1e-9) * 0.9)
    rms = 20 * np.log10(np.sqrt((mix ** 2).mean()) + 1e-12)
    print(f"score: {out}  {len(mix) / SR:.1f}s  RMS {rms:.1f} dBFS")


if __name__ == "__main__":
    main()
