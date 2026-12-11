"""Original background music made from scratch with numpy (no samples, no
copyrighted material). Each seed gives a different key, tempo, chord
progression and instrument mix, so videos don't share one track."""
import sys

import numpy as np
import soundfile as sf

SR = 44100
PROGS = [  # scale degrees (semitones from root) of 4-chord loops
    [(0, 4, 7), (9, 12, 16), (5, 9, 12), (7, 11, 14)],   # I vi IV V
    [(0, 4, 7), (7, 11, 14), (9, 12, 16), (5, 9, 12)],   # I V vi IV
    [(9, 12, 16), (5, 9, 12), (0, 4, 7), (7, 11, 14)],   # vi IV I V
    [(0, 3, 7), (8, 12, 15), (3, 7, 10), (10, 14, 17)],  # i VI III VII
    [(0, 4, 7), (5, 9, 12), (2, 5, 9), (7, 11, 14)],     # I IV ii V
]
MOODS = {
    "upbeat": dict(bpm=(108, 122), drums=1.0, arp=1.0),
    "calm": dict(bpm=(80, 92), drums=0.35, arp=0.7),
    "curious": dict(bpm=(92, 104), drums=0.6, arp=1.0),
    "tech": dict(bpm=(100, 116), drums=0.9, arp=1.2),
}


def f(midi):
    return 440.0 * 2 ** ((midi - 69) / 12)


def env(n, a=0.01, r=0.3):
    t = np.arange(n) / SR
    e = np.minimum(1, t / max(a, 1e-4)) * np.exp(-t / max(r, 1e-4))
    return e


def make(duration, mood="upbeat", seed=1, out="music.wav"):
    rng = np.random.default_rng(seed)
    m = MOODS.get(mood, MOODS["upbeat"])
    bpm = rng.integers(*m["bpm"])
    beat = 60.0 / bpm
    root = 48 + int(rng.integers(0, 12))
    prog = PROGS[int(rng.integers(len(PROGS)))]
    n = int(duration * SR) + SR
    L = np.zeros(n, np.float32)
    R = np.zeros(n, np.float32)
    bar = 4 * beat
    wave = rng.choice(["sine", "tri", "soft_square"])

    def osc(freq, length, kind):
        t = np.arange(length) / SR
        ph = 2 * np.pi * freq * t
        if kind == "tri":
            return (2 / np.pi) * np.arcsin(np.sin(ph))
        if kind == "soft_square":
            return np.tanh(2.2 * np.sin(ph)) * 0.7
        return np.sin(ph)

    t0, ci = 0.0, 0
    while t0 < duration + bar:
        chord = prog[ci % 4]
        s = int(t0 * SR)
        ln = int(bar * SR)
        if s >= n:
            break
        ln = min(ln, n - s)
        # pad
        pad = np.zeros(ln, np.float32)
        for d in chord:
            for det in (-0.08, 0.08):
                pad += osc(f(root + 12 + d + det), ln, "sine") * 0.05
        pe = np.minimum(1, np.arange(ln) / (0.25 * SR)) * np.minimum(1, (ln - np.arange(ln)) / (0.2 * SR))
        L[s:s + ln] += pad * pe
        R[s:s + ln] += pad * pe
        # bass
        for b in range(4):
            bs = s + int(b * beat * SR)
            bl = min(int(beat * SR), n - bs)
            if bl <= 0:
                continue
            tone = osc(f(root - 12 + chord[0]), bl, "sine") * env(bl, 0.005, beat * 0.6) * 0.22
            L[bs:bs + bl] += tone
            R[bs:bs + bl] += tone
        # arpeggio (8th notes)
        pattern = rng.permutation([0, 1, 2, 1, 2, 0, 2, 1]) if rng.random() < 0.3 else [0, 1, 2, 1, 0, 2, 1, 2]
        for k in range(8):
            a_s = s + int(k * beat / 2 * SR)
            al = min(int(beat / 2 * SR * 1.8), n - a_s)
            if al <= 0:
                continue
            note = root + 24 + chord[pattern[k] % 3]
            tone = osc(f(note), al, wave) * env(al, 0.003, 0.18) * 0.07 * m["arp"]
            pan = 0.5 + 0.3 * np.sin(k)
            L[a_s:a_s + al] += tone * (1 - pan)
            R[a_s:a_s + al] += tone * pan
        # drums
        for b in range(8):
            ds = s + int(b * beat / 2 * SR)
            if ds >= n:
                continue
            if b % 2 == 0:  # kick on beats
                kl = min(int(0.25 * SR), n - ds)
                tt = np.arange(kl) / SR
                kick = np.sin(2 * np.pi * (50 + 90 * np.exp(-tt * 30)) * tt) * np.exp(-tt * 12) * 0.35
                L[ds:ds + kl] += kick * m["drums"]
                R[ds:ds + kl] += kick * m["drums"]
            hl = min(int(0.05 * SR), n - ds)
            hat = rng.standard_normal(hl) * np.exp(-np.arange(hl) / SR * 80) * 0.03
            hat = np.diff(np.concatenate([[0], hat]))  # crude high-pass
            L[ds:ds + hl] += hat * m["drums"]
            R[ds:ds + hl] += hat * m["drums"] * 0.8
        t0 += bar
        ci += 1

    out_n = int(duration * SR)
    st = np.stack([L[:out_n], R[:out_n]], axis=1)
    fade = int(1.2 * SR)
    st[-fade:] *= np.linspace(1, 0, fade)[:, None]
    st[:int(0.3 * SR)] *= np.linspace(0, 1, int(0.3 * SR))[:, None]
    st /= max(1e-6, np.abs(st).max()) / 0.8
    sf.write(out, st, SR)
    return {"bpm": int(bpm), "root": root, "wave": str(wave)}


if __name__ == "__main__":
    print(make(float(sys.argv[1]), sys.argv[2], int(sys.argv[3]), sys.argv[4]))
