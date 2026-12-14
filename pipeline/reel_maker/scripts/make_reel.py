#!/usr/bin/env python3
"""Build a vertical reel + cover + post text from a JSON spec.

  python3 make_reel.py reel.json                # full build
  python3 make_reel.py reel.json --stills       # one test frame per scene -> out/stills/
  python3 make_reel.py reel.json --align-only   # print beat timings found in the voice
  python3 make_reel.py reel.json --cover-only

See references/spec.md for the spec format."""
import json, math, os, re, subprocess, sys, shutil
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import engine as E
import cairocffi as cairo


def sh(cmd, **kw):
    return subprocess.run(cmd, capture_output=True, text=True, **kw)


def duration(path):
    return float(sh(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path]).stdout)


# ---------------- alignment: beat boundaries at the voice's pauses ----------------
W_PAUSE = 1.25


def align(voice, texts, noise="-35dB", min_sil=0.12):
    dur = duration(voice)
    log = sh(["ffmpeg", "-i", voice, "-af", f"silencedetect=noise={noise}:d={min_sil}", "-f", "null", "-"]).stderr
    st = [float(x) for x in re.findall(r"silence_start: ([\d.]+)", log)]
    en = [float(x) for x in re.findall(r"silence_end: ([\d.]+)", log)]
    sil = []
    for a, b in zip(st, en):                      # merge silences split by a tiny blip
        if sil and a - sil[-1][1] < 0.06: sil[-1] = (sil[-1][0], b)
        else: sil.append((a, b))
    lead = sil[0][1] if sil and sil[0][0] < 0.05 else 0.0
    tail = sil[-1][0] if sil and sil[-1][1] >= dur - 0.05 else dur
    gaps = [(a, b) for a, b in sil if a > lead + 0.3 and b < tail - 0.3]
    lens = [len(t) for t in texts]; tot = sum(lens)
    # dynamic programming: pick len-1 gaps (in order) minimising distance to char-share targets, favouring long pauses
    n = len(texts) - 1
    targets = [lead + (tail - lead) * sum(lens[:i + 1]) / tot for i in range(n)]
    G = len(gaps)
    if G < n:
        raise SystemExit(f"Only {G} pauses found for {n} beat boundaries. Add '...' between lines or lower --noise.")
    INF = 1e9
    cost = [[INF] * G for _ in range(n)]; back = [[-1] * G for _ in range(n)]
    def c(i, g):
        a, b = gaps[g]; return abs((a + b) / 2 - targets[i]) - W_PAUSE * (b - a)
    for g in range(G): cost[0][g] = c(0, g)
    for i in range(1, n):
        best, bi = INF, -1
        for g in range(G):
            if g - 1 >= 0 and cost[i - 1][g - 1] < best: best, bi = cost[i - 1][g - 1], g - 1
            if best < INF: cost[i][g] = best + c(i, g); back[i][g] = bi
    g = min(range(G), key=lambda g: cost[n - 1][g]); picks = [g]
    for i in range(n - 1, 0, -1): g = back[i][g]; picks.append(g)
    picks = picks[::-1]
    beats, prev = [], lead
    for i, t in enumerate(texts):
        if i < n:
            a, b = gaps[picks[i]]; beats.append((prev, a)); prev = b
        else:
            beats.append((prev, tail))
    return [(round(a, 3), round(b, 3)) for a, b in beats]


def loudness(voice, total):
    SR = 16000
    raw = sh_bytes(["ffmpeg", "-v", "error", "-i", voice, "-ac", "1", "-ar", str(SR), "-f", "f32le", "-"])
    a = np.frombuffer(raw, np.float32); hop = SR // E.FPS; n = len(a) // hop
    r = np.sqrt((a[:n * hop].reshape(n, hop) ** 2).mean(1)); r = np.clip(r / (np.percentile(r, 95) + 1e-9), 0, 1.2)
    r = np.convolve(r, [.25, .5, .25], "same")
    need = int(total * E.FPS) + 10
    return np.concatenate([r, np.zeros(max(0, need - len(r)))])


def sh_bytes(cmd):
    return subprocess.run(cmd, capture_output=True).stdout


# ---------------- music bed + whooshes, ducked under the voice ----------------
def mix(voice, cuts, total, out, music_gain=1.0):
    SR = 44100
    v = np.frombuffer(sh_bytes(["ffmpeg", "-v", "error", "-i", voice, "-ac", "1", "-ar", str(SR), "-f", "f32le", "-"]), np.float32).astype(float)
    v = v / (np.abs(v).max() + 1e-9) * 0.9
    N = int(total * SR); voice_t = np.zeros(N); voice_t[:min(N, len(v))] = v[:N]
    rng = np.random.default_rng(1); bed = np.zeros(N + SR); beat = 60 / 118
    t = np.arange(int(.35 * SR)) / SR; kick = np.sin(2 * np.pi * (50 + 90 * np.exp(-t * 30)) * t) * np.exp(-t * 9)
    th = np.arange(int(.05 * SR)) / SR; hat = np.diff(rng.standard_normal(len(th)) * np.exp(-th * 80), prepend=0)
    k = 0
    while k * beat < total:
        s = int(k * beat * SR)
        if k % 2 == 0: bed[s:s + len(kick)] += kick
        h = int((k + .5) * beat * SR); bed[h:h + len(hat)] += hat * .35; k += 1
    tt = np.arange(N + SR) / SR
    bed += sum(np.sin(2 * np.pi * f * tt) for f in (110, 164.8, 220, 261.6)) / 4 * .22
    bed *= .085 * music_gain  # spec "music_gain": 0.56 is about -5 dB
    for c in cuts[1:-1]:
        L = int(.4 * SR); nz = np.convolve(rng.standard_normal(L), np.ones(10) / 10, "same") * np.sin(np.linspace(0, np.pi, L)) ** 2 * .25
        s = int((c - .2) * SR); bed[s:s + L] += nz[:len(bed[s:s + L])]
    bed = bed[:N]; env = np.convolve(np.abs(voice_t), np.ones(4410) / 4410, "same")
    m = voice_t + bed * (1 - .45 * np.clip(env * 8, 0, 1)); f = SR; m[-f:] *= np.linspace(1, 0, f)
    m = (m / (np.abs(m).max() + 1e-9) * .95).astype(np.float32)
    p = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "f32le", "-ar", str(SR), "-ac", "1", "-i", "-", out], stdin=subprocess.PIPE)
    p.stdin.write(m.tobytes()); p.stdin.close(); p.wait()


# ---------------- cover (1080x1920, key content inside the centre 1080x1350) ----------------
def make_cover(spec, out_path):
    cv = spec.get("cover", {})
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, E.W, E.H); ctx = cairo.Context(surf)
    E.background(ctx, 0.0)
    ctx.set_source_rgba(0.98, 0.95, 0.88, 0.35); ctx.paint()
    lines = cv.get("lines", ["YOUR", "HOOK"]); hi = cv.get("highlight", len(lines) - 1)
    size = cv.get("size", 150)
    y = 520 - (len(lines) - 2) * 90
    for k, ln in enumerate(lines):
        sz = size; w = E.tw(ctx, ln, E.HEAD, sz)
        if w > 900: sz = size * 900 / w; w = E.tw(ctx, ln, E.HEAD, sz)   # long line: shrink to fit the frame
        x = E.W / 2 - w / 2
        ctx.save(); ctx.translate(E.W / 2, y); ctx.rotate(-0.03 if k % 2 == 0 else 0.02); ctx.translate(-E.W / 2, -y)
        E.shadow(ctx, x - 34, y - sz * .78, w + 68, sz * 1.05, 6, 1, 16, 10)
        ctx.new_path(); ctx.rectangle(x - 34, y - sz * .78, w + 68, sz * 1.05)
        E.fill(ctx, E.RED if k == hi else E.PAPER)
        E.text(ctx, ln, E.W / 2, y + sz * .1, E.HEAD, sz, E.WHITE if k == hi else E.INK)
        ctx.restore(); y += size * 1.2
    if cv.get("sticker"):
        ctx.save(); ctx.translate(780, y + 20); ctx.rotate(0.12)
        w = E.tw(ctx, cv["sticker"], E.BODY, 48, True) + 70
        E.box(ctx, -w / 2, -48, w, 96, 48, E.YEL); E.text(ctx, cv["sticker"], 0, 16, E.BODY, 48, E.INK, True)
        ctx.restore()
    E.presenter(ctx, 0.6, 2.0, "point", 0.35)
    if cv.get("tag"):
        w = E.tw(ctx, cv["tag"], E.BODY, 44, True) + 80
        E.box(ctx, E.W / 2 - w / 2, 1530, w, 90, 45, E.INK); E.text(ctx, cv["tag"], E.W / 2, 1590, E.BODY, 44, E.WHITE, True)
    png = out_path.replace(".jpg", ".png"); surf.write_to_png(png)
    sh(["ffmpeg", "-v", "error", "-y", "-i", png, "-q:v", "2", out_path]); os.remove(png)
    return out_path


# ---------------- main build ----------------
def build(spec_path, mode="full"):
    spec = json.load(open(spec_path)); base = os.path.dirname(os.path.abspath(spec_path))
    P = lambda p: p if os.path.isabs(p) else os.path.join(base, p)
    out_dir = P(spec.get("out_dir", "out")); os.makedirs(out_dir, exist_ok=True)
    name = spec.get("name", "reel")
    if mode == "cover":
        print(make_cover(spec, os.path.join(out_dir, f"{name} cover.jpg"))); return
    voice = P(spec["voice"]); beats = spec["beats"]
    if any("start" not in b for b in beats):
        times = align(voice, [b["text"] for b in beats], spec.get("noise", "-35dB"))
        for b, (a, e) in zip(beats, times): b["start"], b["end"] = a, e
    for b in beats: print(f'{b["start"]:6.2f}-{b["end"]:6.2f}  {b["text"]}')
    if mode == "align":
        json.dump(spec, open(spec_path.replace(".json", ".aligned.json"), "w"), indent=1, ensure_ascii=False); return
    total = beats[-1]["end"] + spec.get("tail", 1.6)
    cuts = [0.0] + [(beats[i]["end"] + beats[i + 1]["start"]) / 2 for i in range(len(beats) - 1)] + [total]
    for i, b in enumerate(beats[:-1]):              # optional: hold a scene a bit into the next line
        if b.get("hold"): cuts[i + 1] = min(beats[i + 1]["end"] - .5, cuts[i + 1] + b["hold"])
    dur = [cuts[i + 1] - cuts[i] for i in range(len(beats))]
    CH = [c for b in beats for c in E.chunk_words(E.word_times(b))]
    env = loudness(voice, total)
    for i, b in enumerate(beats):                   # reveal timing from the spoken word
        s = b["scene"]
        if s["type"] == "reveal":
            word = s.get("reveal_word", "").lower().strip(".,!?")
            wt = [w for w in E.word_times(b) if w[0].lower().strip(".,!?") == word]
            s["_reveal_t"] = (wt[0][1] if wt else b["start"] + .5 * (b["end"] - b["start"])) - cuts[i]
        for k in ("frames",):
            if k in s: s[k] = P(s[k])

    def frame(i, t):
        T = cuts[i] + t; b = beats[i]; s = b["scene"]
        surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, E.W, E.H); ctx = cairo.Context(surf)
        ctx.save()
        z = 1.0 + 0.025 * (T / total) + 0.03 * (1 - E.eout(E.prog(t, 0, .35)))
        ctx.translate(E.W / 2, E.H * .45); ctx.scale(z, z); ctx.translate(-E.W / 2, -E.H * .45)
        night = 1.0 if b.get("night") else 0.0
        if b.get("night") and i + 1 < len(beats) and not beats[i + 1].get("night"):
            night = 1 - E.prog(t, dur[i] - .6, dur[i])
        E.background(ctx, night)
        st = bool(b.get("settled"))  # beat field: headline + panel already in place at the beat's first frame
        E.draw_panel(ctx, s["type"], t, dur[i], T, s, st)
        E.presenter(ctx, T, t, b.get("pose", "point"), float(env[min(len(env) - 1, int(T * E.FPS))]), not (st and t < .4))
        ctx.restore()
        hl = b.get("headline", ["", ""])
        E.headline(ctx, max(t, .4) if st else t, hl[0], hl[1])
        E.captions(ctx, T, CH)
        return surf

    if mode == "stills":
        d = os.path.join(out_dir, "stills"); os.makedirs(d, exist_ok=True)
        for i in range(len(beats)):
            frame(i, min(dur[i] - .3, max(.6, dur[i] * .7))).write_to_png(os.path.join(d, f"scene{i+1:02d}.png"))
        sh(["ffmpeg", "-v", "error", "-y", "-pattern_type", "glob", "-i", os.path.join(d, "scene*.png"), "-vf",
            f"scale=270:-1,tile={min(5, len(beats))}x{math.ceil(len(beats) / 5)}", os.path.join(d, "contact.png")])
        print(os.path.join(d, "contact.png")); return

    tmp = os.path.join(out_dir, "parts"); os.makedirs(tmp, exist_ok=True); lst = []
    for i in range(len(beats)):
        f0, f1 = int(round(cuts[i] * E.FPS)), int(round(cuts[i + 1] * E.FPS))
        part = os.path.join(tmp, f"scene{i+1:02d}.mp4"); t_part = part.replace(".mp4", ".tmp.mp4")
        p = subprocess.Popen(["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "bgra", "-s", f"{E.W}x{E.H}", "-r", str(E.FPS),
                              "-i", "-", "-c:v", "libx264", "-preset", "veryfast", "-crf", "19", "-pix_fmt", "yuv420p", t_part], stdin=subprocess.PIPE)
        for f in range(f0, f1):
            surf = frame(i, f / E.FPS - cuts[i]); surf.flush()   # keep the surface alive while its pixels are copied
            p.stdin.write(bytes(surf.get_data())); del surf
        p.stdin.close()
        if p.wait() != 0: raise SystemExit(f"encode failed on scene {i+1}")
        os.replace(t_part, part); lst.append(f"file '{part}'"); print(f"scene {i+1}/{len(beats)} done", flush=True)
    open(os.path.join(tmp, "list.txt"), "w").write("\n".join(lst))
    video = os.path.join(tmp, "video.mp4"); audio = os.path.join(tmp, "mix.wav")
    sh(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", os.path.join(tmp, "list.txt"), "-c", "copy", video])
    mix(voice, cuts, total, audio, float(spec.get("music_gain", 1.0)))
    final = os.path.join(out_dir, f"{name}.mp4")
    sh(["ffmpeg", "-v", "error", "-y", "-i", video, "-i", audio, "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-af", "loudnorm=I=-14:TP=-1.5:LRA=11", "-ar", "44100", "-c:a", "aac", "-b:a", "192k",
        "-shortest", "-movflags", "+faststart", final])
    cover = make_cover(spec, os.path.join(out_dir, f"{name} cover.jpg"))
    post = spec.get("post", {})
    kw = next((b["scene"].get("keyword") for b in beats if b["scene"]["type"] == "cta"), "")
    route = spec.get("link_route", "comment_reply")
    ask = ""  # the caption itself ends with the keyword ask (plan_schema.md); nothing is added here
    txt = [f"TITLE:\n{post.get('yt_title', '')}\n", f"CAPTION (this version's post text):\n{post.get('caption', '')}",
           ask, " ".join(post.get("hashtags", [])),
           f"\n\nCOVER: upload '{os.path.basename(cover)}' as this version's cover (Reel cover or Short thumbnail)."]
    open(os.path.join(out_dir, f"{name} post.txt"), "w").write("\n".join(txt))
    shutil.rmtree(tmp, ignore_errors=True)
    print("VIDEO", final, round(duration(final), 2), "s"); print("COVER", cover)


if __name__ == "__main__":
    a = sys.argv[1:]
    if not a: print(__doc__); sys.exit(1)
    mode = "stills" if "--stills" in a else "align" if "--align-only" in a else "cover" if "--cover-only" in a else "full"
    build(a[0], mode)
