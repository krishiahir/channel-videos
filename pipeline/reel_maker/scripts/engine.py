"""Reel engine: light illustrated desk scene + presenter + paper headlines + word captions + scene panels.
Everything is drawn with cairo at 1080x1920, 30 fps. Driven by a spec dict (see references/spec.md)."""
import math, os, random
import numpy as np
import cairocffi as cairo

W, H, FPS = 1080, 1920, 30


def _font_or(name, fallback):
    try:
        import subprocess
        out = subprocess.run(["fc-list", ":", "family"], capture_output=True, text=True).stdout
        return name if name.lower() in out.lower() else fallback
    except Exception:
        return fallback


HEAD = _font_or("Anton", "DejaVu Sans")        # condensed display
BODY = _font_or("DM Sans", "DejaVu Sans")      # UI + captions
MONO = _font_or("DejaVu Sans Mono", "Monospace")
SERIF = _font_or("Gelasio", "DejaVu Serif")

INK = (0.13, 0.12, 0.16); GREY = (0.45, 0.46, 0.52); LINE = (0.89, 0.88, 0.86); WHITE = (1, 1, 1)
RED = (0.90, 0.25, 0.20); GREEN = (0.16, 0.62, 0.40); BLUE = (0.20, 0.45, 0.95); YEL = (1.0, 0.84, 0.25)
PAPER = (0.99, 0.97, 0.92); PURPLE = (0.55, 0.35, 0.85); ORANGE = (0.85, 0.47, 0.34)
SKIN = (0.80, 0.56, 0.42); SKIN_D = (0.68, 0.45, 0.33); HAIR = (0.15, 0.11, 0.10)
HOOD = (0.17, 0.42, 0.47); HOOD_D = (0.13, 0.33, 0.37)
NAMED = {"ink": INK, "grey": GREY, "white": WHITE, "red": RED, "green": GREEN, "blue": BLUE, "yellow": YEL,
         "paper": PAPER, "purple": PURPLE, "orange": ORANGE}
DESK_Y = 1450
PX, PY, PW, PH = 110, 330, 860, 760


def colr(c):
    if isinstance(c, str):
        if c.startswith("#"):
            c = c.lstrip("#"); return tuple(int(c[i:i + 2], 16) / 255 for i in (0, 2, 4))
        return NAMED.get(c, INK)
    return tuple(c)


# ---------------- maths / drawing helpers ----------------
def clamp(x, a=0.0, b=1.0): return max(a, min(b, x))
def prog(t, a, b): return clamp((t - a) / (b - a)) if b > a else float(t >= a)
def eout(x): return 1 - (1 - x) ** 3
def eback(x):
    c = 1.9; x -= 1; return 1 + (c + 1) * x ** 3 + c * x ** 2


def font(ctx, fam, size, bold=False):
    ctx.select_font_face(fam, cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD if bold else cairo.FONT_WEIGHT_NORMAL)
    ctx.set_font_size(size)


def tw(ctx, s, fam=BODY, size=40, bold=False):
    font(ctx, fam, size, bold); return ctx.text_extents(s)[4]


def text(ctx, s, x, y, fam=BODY, size=40, col=WHITE, bold=False, align="c", alpha=1.0):
    font(ctx, fam, size, bold)
    adv = ctx.text_extents(s)[4]
    if align == "c": x -= adv / 2
    elif align == "r": x -= adv
    ctx.new_path(); ctx.set_source_rgba(*col, alpha); ctx.move_to(x, y); ctx.show_text(s); ctx.new_path()
    return adv


def rrect(ctx, x, y, w, h, r):
    r = min(r, w / 2, h / 2)
    ctx.new_sub_path()
    ctx.arc(x + w - r, y + r, r, -math.pi / 2, 0); ctx.arc(x + w - r, y + h - r, r, 0, math.pi / 2)
    ctx.arc(x + r, y + h - r, r, math.pi / 2, math.pi); ctx.arc(x + r, y + r, r, math.pi, 3 * math.pi / 2)
    ctx.close_path()


def fill(ctx, c, a=1.0): ctx.set_source_rgba(*c, a); ctx.fill()
def box(ctx, x, y, w, h, r, c, a=1.0): ctx.new_path(); rrect(ctx, x, y, w, h, r); fill(ctx, c, a)


def shadow(ctx, x, y, w, h, r, a=1.0, spread=26, dy=18):
    for k in range(6):
        s = spread * (k + 1) / 6
        ctx.new_path(); rrect(ctx, x - s / 2, y - s / 2 + dy, w + s, h + s, r + s / 2)
        ctx.set_source_rgba(0.25, 0.18, 0.1, 0.035 * a); ctx.fill()


def card(ctx, x, y, w, h, a=1.0, title=None, tcol=GREEN, r=30):
    shadow(ctx, x, y, w, h, r, a); box(ctx, x, y, w, h, r, WHITE, a)
    if title:
        ctx.save(); ctx.new_path(); rrect(ctx, x, y, w, h, r); ctx.clip()
        ctx.rectangle(x, y, w, 92); fill(ctx, tcol, a); ctx.restore()
        text(ctx, title, x + 40, y + 60, BODY, 34, WHITE, True, "l", a)


def check(ctx, cx, cy, s, c=WHITE, lw=6, a=1.0):
    ctx.new_path(); ctx.set_source_rgba(*c, a); ctx.set_line_width(lw); ctx.set_line_cap(cairo.LINE_CAP_ROUND)
    ctx.move_to(cx - s * .45, cy); ctx.line_to(cx - s * .1, cy + s * .35); ctx.line_to(cx + s * .5, cy - s * .4); ctx.stroke()


def badge(ctx, cx, cy, r, c=GREEN, a=1.0):
    ctx.new_path(); ctx.arc(cx, cy, r, 0, 2 * math.pi); fill(ctx, c, a); check(ctx, cx, cy, r * .95, lw=r * .22, a=a)


def avatar(ctx, cx, cy, r, letter, c, a=1.0):
    ctx.new_path(); ctx.arc(cx, cy, r, 0, 2 * math.pi); fill(ctx, c, a)
    text(ctx, letter, cx, cy + r * .36, BODY, r * 1.0, WHITE, True, alpha=a)


def typed(s, t, t0, cps=22):
    n = int(max(0, t - t0) * cps); return s[:n], n < len(s)


def popin(ctx, t, t0, cx, cy, dur=0.4):
    q = eback(prog(t, t0, t0 + dur))
    s = clamp(q, 0.001, 2)
    ctx.translate(cx, cy); ctx.scale(s, s); ctx.translate(-cx, -cy)
    return clamp(q)


def stamp(ctx, t, t0, cx, cy, label, c=RED, size=96, rot=-0.13):
    p = prog(t, t0, t0 + 0.25)
    if p <= 0: return
    s = 1.7 - 0.7 * eout(p)
    w_ = tw(ctx, label, HEAD, size)
    ctx.save(); ctx.translate(cx, cy); ctx.rotate(rot); ctx.scale(s, s)
    w, h = w_ + 70, size * 1.15
    ctx.new_path(); rrect(ctx, -w / 2, -h / 2, w, h, 14); ctx.set_source_rgba(*c, p); ctx.set_line_width(10); ctx.stroke()
    ctx.new_path(); rrect(ctx, -w / 2 + 12, -h / 2 + 12, w - 24, h - 24, 8); ctx.set_line_width(3); ctx.stroke()
    text(ctx, label, 0, size * .36, HEAD, size, c, alpha=p)
    ctx.restore()


def strike(ctx, x, y, w, p, c=RED, lw=8):
    if p <= 0: return
    ctx.new_path(); ctx.move_to(x, y); ctx.line_to(x + w * p, y); ctx.set_source_rgb(*c); ctx.set_line_width(lw); ctx.stroke()


# ---------------- background ----------------
_BG = None


def make_bg():
    import cv2
    s = cairo.ImageSurface(cairo.FORMAT_ARGB32, W, H); c = cairo.Context(s)
    c.set_source_rgb(0.95, 0.90, 0.82); c.paint()
    c.rectangle(0, 980, W, DESK_Y - 980); c.set_source_rgb(0.90, 0.83, 0.72); c.fill()
    for x in range(0, W, 70):
        c.rectangle(x, 990, 3, DESK_Y - 990); c.set_source_rgba(0.6, 0.5, 0.38, 0.18); c.fill()
    c.rectangle(0, 975, W, 10); c.set_source_rgb(0.84, 0.75, 0.62); c.fill()
    c.rectangle(40, 170, 330, 420); c.set_source_rgb(0.25, 0.30, 0.43); c.fill()
    c.rectangle(58, 188, 294, 384); c.set_operator(cairo.OPERATOR_CLEAR); c.fill(); c.set_operator(cairo.OPERATOR_OVER)
    c.rectangle(201, 188, 8, 384); c.rectangle(58, 376, 294, 8); c.set_source_rgb(0.25, 0.30, 0.43); c.fill()
    c.rectangle(720, 700, 320, 16); c.set_source_rgb(0.55, 0.36, 0.22); c.fill()
    for i, (w_, h_, cc) in enumerate([(34, 120, (.85, .35, .3)), (28, 100, (.25, .45, .6)), (40, 130, (.95, .75, .3)), (30, 110, (.35, .55, .4))]):
        c.rectangle(760 + i * 48, 700 - h_, w_, h_); c.set_source_rgb(*cc); c.fill()
    c.rectangle(930, 1210, 110, 190); c.set_source_rgb(0.80, 0.42, 0.30); c.fill()
    for k in range(9):
        c.save(); c.translate(985, 1215); c.rotate(-2.6 + k * 0.33 + math.pi / 2); c.scale(1, 0.32)
        c.arc(0, -150, 150, 0, 2 * math.pi); c.restore(); c.set_source_rgb(0.30 + 0.04 * (k % 2), 0.56, 0.36); c.fill()
    c.rectangle(538, 0, 4, 70); c.set_source_rgb(0.2, 0.2, 0.25); c.fill()
    c.move_to(470, 130); c.curve_to(480, 60, 600, 60, 610, 130); c.close_path(); c.set_source_rgb(0.16, 0.20, 0.32); c.fill()
    c.rectangle(0, DESK_Y, W, H - DESK_Y); c.set_source_rgb(0.74, 0.47, 0.27); c.fill()
    c.rectangle(0, DESK_Y, W, 22); c.set_source_rgb(0.84, 0.57, 0.34); c.fill()
    for k in range(6):
        c.rectangle(0, DESK_Y + 90 + k * 80, W, 3); c.set_source_rgba(0.5, 0.3, 0.15, 0.12); c.fill()
    c.rectangle(760, 1520, 230, 30); c.set_source_rgb(0.30, 0.35, 0.55); c.fill()
    arr = np.ndarray((H, W, 4), np.uint8, s.get_data())
    bl = cv2.resize(cv2.GaussianBlur(cv2.resize(arr, (W // 4, H // 4)), (0, 0), 2.2), (W, H))
    out = cairo.ImageSurface(cairo.FORMAT_ARGB32, W, H)
    np.ndarray((H, W, 4), np.uint8, out.get_data())[:] = bl; out.mark_dirty()
    return out


def background(ctx, night=0.0):
    global _BG
    if _BG is None: _BG = make_bg()
    g = cairo.LinearGradient(0, 188, 0, 572)
    day = ((0.55, 0.78, 0.95), (0.85, 0.93, 0.98)); nt = ((0.05, 0.07, 0.20), (0.15, 0.17, 0.35))
    for k in (0, 1):
        g.add_color_stop_rgb(k, *[day[k][j] * (1 - night) + nt[k][j] * night for j in range(3)])
    ctx.new_path(); ctx.rectangle(40, 170, 330, 420); ctx.set_source(g); ctx.fill()
    if night > 0:
        ctx.new_path(); ctx.arc(290, 260, 34, 0, 2 * math.pi); ctx.set_source_rgba(1, .95, .8, night); ctx.fill()
        ctx.new_path(); ctx.arc(306, 250, 30, 0, 2 * math.pi); ctx.set_source_rgba(0.06, .08, .22, night); ctx.fill()
    ctx.set_source_surface(_BG); ctx.paint()
    g = cairo.RadialGradient(540, 140, 10, 540, 140, 520)
    g.add_color_stop_rgba(0, 1, 0.9, 0.6, 0.35 + 0.25 * night); g.add_color_stop_rgba(1, 1, 0.9, 0.6, 0)
    ctx.set_source(g); ctx.paint()
    if night > 0:
        ctx.set_source_rgba(0.10, 0.12, 0.30, 0.16 * night); ctx.paint()


# ---------------- presenter ----------------
def presenter(ctx, T, t, pose="point", e=0.0, blink_ok=True):
    """pose: point | idle | surprised | sleep | worried (wide eyes, raised inner brows, no smile for the whole beat).
    e = voice loudness 0..1 for lip sync. blink_ok=False keeps the eyes open."""
    sleep = pose == "sleep"; worried = pose == "worried"; surprised = (pose == "surprised" and t < 1.2) or worried
    pointing = pose == "point"
    cx = 250; bob = math.sin(T * 2.2) * 5
    tilt = (0.16 if sleep else 0.04 * math.sin(T * 1.3)) + e * 0.05
    hy = 1185 + bob + (25 if sleep else 0)
    ctx.save(); ctx.new_path()
    ctx.move_to(cx - 175, DESK_Y + 30); ctx.curve_to(cx - 170, 1335, cx - 120, 1300, cx, 1297)
    ctx.curve_to(cx + 120, 1300, cx + 170, 1335, cx + 175, DESK_Y + 30); ctx.close_path(); fill(ctx, HOOD)
    ctx.move_to(cx - 70, 1301); ctx.curve_to(cx - 40, 1355, cx + 40, 1355, cx + 70, 1301); fill(ctx, HOOD_D)
    for dx in (-28, 28):
        ctx.move_to(cx + dx, 1327); ctx.line_to(cx + dx * 1.1, 1405); ctx.set_source_rgb(.95, .95, .95); ctx.set_line_width(6); ctx.stroke()
    ctx.rectangle(cx - 32, hy + 60, 64, 70); fill(ctx, SKIN_D)
    rp = eout(prog(t, 0.3, 0.8)) if pointing else 0
    sx, sy = cx + 130, 1365; hx = sx + 60 + rp * 120; hyh = DESK_Y + 10 - rp * (360 + 12 * math.sin(T * 3))
    ctx.set_line_cap(cairo.LINE_CAP_ROUND)
    ctx.move_to(sx, sy); ctx.curve_to(sx + 40, sy - 20 * rp, hx - 30, hyh + 60, hx, hyh)
    ctx.set_source_rgb(*HOOD_D); ctx.set_line_width(62); ctx.stroke()
    ctx.new_path(); ctx.arc(hx, hyh, 36, 0, 2 * math.pi); fill(ctx, SKIN)
    if rp > 0.3:
        ctx.save(); ctx.translate(hx, hyh); ctx.rotate(-0.9); ctx.new_path(); rrect(ctx, -8, -78, 20, 60, 10); fill(ctx, SKIN); ctx.restore()
    ctx.save(); ctx.translate(cx, hy); ctx.rotate(tilt)
    for ex in (-92, 92):
        ctx.new_path(); ctx.arc(ex, 10, 22, 0, 2 * math.pi); fill(ctx, SKIN_D)
    ctx.save(); ctx.scale(1, 1.12); ctx.new_path(); ctx.arc(0, 0, 92, 0, 2 * math.pi); ctx.restore(); fill(ctx, SKIN)
    ctx.save(); ctx.scale(1, 1.12); ctx.new_path(); ctx.arc(0, 0, 92, 0.75, math.pi - 0.75); ctx.restore()
    ctx.close_path(); ctx.set_source_rgba(0.35, 0.22, 0.16, 0.16); ctx.fill()
    ctx.move_to(-96, -10); ctx.curve_to(-110, -120, -30, -150, 30, -128); ctx.curve_to(90, -150, 120, -90, 98, -12)
    ctx.curve_to(90, -60, 40, -82, 0, -70); ctx.curve_to(-40, -86, -86, -60, -96, -10); fill(ctx, HAIR)
    by = -46 - (14 if surprised else 0) - e * 6
    ctx.set_source_rgb(*HAIR); ctx.set_line_width(10)
    for sn in (-1, 1):
        ctx.new_path(); ctx.move_to(sn * 22, by - (16 if worried else 5)); ctx.line_to(sn * 62, by + (8 if worried else 1)); ctx.stroke()
    blink = blink_ok and (T % 3.7) < 0.12
    for sn in (-1, 1):
        ex = sn * 40
        if sleep or blink:
            ctx.set_line_width(6); ctx.new_path(); ctx.arc(ex, -12, 16, 0.3, math.pi - 0.3); ctx.stroke()
        else:
            rr = 19 if surprised else 16
            ctx.new_path(); ctx.arc(ex, -14, rr, 0, 2 * math.pi); fill(ctx, WHITE)
            ctx.new_path(); ctx.arc(ex + 4, -12, 9, 0, 2 * math.pi); fill(ctx, INK)
            ctx.new_path(); ctx.arc(ex + 7, -16, 3, 0, 2 * math.pi); fill(ctx, WHITE)
            ctx.set_source_rgb(*HAIR)
    ctx.new_path(); ctx.move_to(-4, 0); ctx.curve_to(-12, 26, 4, 30, 10, 26); ctx.set_source_rgb(*SKIN_D); ctx.set_line_width(5); ctx.stroke()
    m = clamp(e * 1.6)
    if sleep:
        ctx.new_path(); ctx.move_to(-14, 52); ctx.line_to(14, 52); ctx.set_source_rgb(*INK); ctx.set_line_width(5); ctx.stroke()
    elif worried and m < 0.08:  # small open "o" instead of the resting smile
        ctx.save(); ctx.translate(0, 46); ctx.scale(1, 1.25); ctx.new_path(); ctx.arc(0, 0, 13, 0, 2 * math.pi); ctx.restore(); fill(ctx, (.40, .12, .12))
    elif m < 0.08:
        ctx.new_path(); ctx.arc(0, 36, 26, 0.35, math.pi - 0.35); ctx.set_source_rgb(.45, .18, .16); ctx.set_line_width(6); ctx.stroke()
    else:
        ctx.save(); ctx.translate(0, 50); ctx.scale(1, 0.3 + m * 0.5); ctx.new_path(); ctx.arc(0, 0, 23, 0, 2 * math.pi); ctx.restore()
        fill(ctx, (.40, .12, .12)); ctx.rectangle(-14, 50 - (0.3 + m * .5) * 23, 28, 6); fill(ctx, WHITE, .9)
    ctx.restore()
    if sleep:
        for k in range(3):
            z = (T * 0.7 + k / 3) % 1
            text(ctx, "z", cx + 110 + z * 70, hy - 110 - z * 150, BODY, 34 + k * 10, GREY, True, alpha=1 - z)
    ctx.restore()


# ---------------- headline + captions ----------------
def headline(ctx, t, a_txt, b_txt, y=270, size=92):
    p = eback(prog(t, 0.05, 0.4))
    wa = tw(ctx, a_txt + " ", HEAD, size) if a_txt else 0; wb = tw(ctx, b_txt, HEAD, size)
    width = wa + wb + 40; x = W / 2 - width / 2
    s = clamp(p, 0.01, 2); a = clamp(p)
    ctx.save(); ctx.translate(W / 2, y); ctx.rotate(-0.02); ctx.scale(s, s); ctx.translate(-W / 2, -y)
    shadow(ctx, x - 28, y - 70, width + 56, 112, 6, a, 14, 8)
    ctx.new_path(); ctx.rectangle(x - 28, y - 70, width + 56, 112); fill(ctx, PAPER, a)
    ctx.rectangle(x + wa - 8, y - 62, wb + 28, 96); fill(ctx, RED, a)
    if a_txt: text(ctx, a_txt, x, y + 12, HEAD, size, INK, align="l", alpha=a)
    text(ctx, b_txt, x + wa + 6, y + 12, HEAD, size, WHITE, align="l", alpha=a)
    ctx.restore()


def word_times(beat):
    words = beat["text"].split(); tot = sum(len(w) + 1.5 for w in words)
    t, out, span = beat["start"], [], beat["end"] - beat["start"]
    for w in words:
        d = span * (len(w) + 1.5) / tot; out.append([w, t, t + d]); t += d
    return out


def chunk_words(seq, n=3):
    res, cur = [], []
    for w in seq:
        cur.append(w)
        if len(cur) == n or w[0][-1] in ".,?!":
            res.append(cur); cur = []
    if cur: res.append(cur)
    return res


def captions(ctx, T, CH, y=1610):
    cur = None
    for k, ch in enumerate(CH):
        nxt = CH[k + 1][0][1] if k + 1 < len(CH) else ch[-1][2] + 0.6
        if ch[0][1] - 0.04 <= T < min(nxt, ch[-1][2] + 0.6): cur = ch
    if not cur: return
    font(ctx, BODY, 60, True)
    words = [w[0] for w in cur]; sp = ctx.text_extents(" ")[4]
    ws = [tw(ctx, w, BODY, 60, True) for w in words]; total = sum(ws) + sp * (len(ws) - 1)
    x = W / 2 - total / 2
    p = eback(prog(T, cur[0][1] - 0.04, cur[0][1] + 0.14)); s = .9 + .1 * clamp(p, 0, 1.2)
    ctx.save(); ctx.translate(W / 2, y - 20); ctx.rotate(0.012); ctx.scale(s, s); ctx.translate(-W / 2, -(y - 20))
    shadow(ctx, x - 30, y - 68, total + 60, 96, 4, 1, 12, 6)
    ctx.new_path(); ctx.rectangle(x - 30, y - 68, total + 60, 96); fill(ctx, PAPER)
    for w, wd, wt in zip(words, ws, cur):
        if wt[1] <= T <= wt[2] + 0.04:
            ctx.rectangle(x - 8, y - 56, wd + 16, 74); fill(ctx, YEL)
        text(ctx, w, x, y, BODY, 60, INK, True, "l"); x += wd + sp
    ctx.restore()


# ---------------- footage (phone / browser) ----------------
_fcache = {}


def footage_surface(fdir, ft, w, h):
    import cv2
    files = sorted(os.listdir(fdir))
    idx = int(clamp(round(ft * 30), 0, len(files) - 1))
    key = (fdir, idx, w, h)
    if key not in _fcache:
        if len(_fcache) > 60: _fcache.clear()
        im = cv2.imread(os.path.join(fdir, files[idx]))
        ih, iw = im.shape[:2]
        sc = max(w / iw, h / ih); im = cv2.resize(im, (int(iw * sc + .5), int(ih * sc + .5)), interpolation=cv2.INTER_AREA)
        oy, ox = (im.shape[0] - h) // 2, (im.shape[1] - w) // 2
        im = cv2.cvtColor(np.ascontiguousarray(im[oy:oy + h, ox:ox + w]), cv2.COLOR_BGR2BGRA)
        s = cairo.ImageSurface(cairo.FORMAT_ARGB32, w, h)
        np.ndarray((h, w, 4), np.uint8, s.get_data(), strides=(s.get_stride(), 4, 1))[:] = im; s.mark_dirty()
        _fcache[key] = s
    return _fcache[key]


# ---------------- panels (scene types) ----------------
def P_phone_lock(ctx, t, d, T, s):
    x, y, w, h = 360, 350, 440, 730
    if s.get("slide_up"):
        a = eout(prog(t, 0, 0.5)); ctx.translate(0, (1 - a) * 300)
    shadow(ctx, x, y, w, h, 60, 1, 40, 24); box(ctx, x, y, w, h, 60, (0.1, 0.1, 0.12))
    g = cairo.LinearGradient(0, y, 0, y + h); g.add_color_stop_rgb(0, .12, .14, .33); g.add_color_stop_rgb(1, .33, .20, .42)
    ctx.new_path(); rrect(ctx, x + 16, y + 16, w - 32, h - 32, 46); ctx.set_source(g); ctx.fill()
    box(ctx, x + w / 2 - 70, y + 34, 140, 36, 18, (.05, .05, .06))
    text(ctx, s.get("date", "Sunday, 14 December"), x + w / 2, y + 150, BODY, 28, WHITE, True, alpha=.85)
    tm = s.get("time", "3:00"); notes = s.get("notifications", [])
    if not notes and int(T * 2) % 2: tm = tm.replace(":", " ")
    text(ctx, tm, x + w / 2, y + 270, BODY, 150, WHITE, True)
    if not notes:
        box(ctx, x + w / 2 - 110, y + 330, 220, 52, 26, WHITE, .15)
        text(ctx, s.get("status", "Sleep mode"), x + w / 2, y + 366, BODY, 28, WHITE, True, alpha=.9)
    pre = int(s.get("stacked", 0))  # this many notifications are already on screen at t=0
    for k, (app, msg) in enumerate(notes[:4]):
        t0 = -1.0 if k < pre else 0.35 + (k - pre) * 0.55
        q = eback(prog(t, t0, t0 + 0.35))
        if q <= 0: continue
        ny = y + 325 + k * 94
        ctx.save(); popin(ctx, t, t0, x + w / 2, ny + 44, 0.35)
        box(ctx, x + 30, ny, w - 60, 88, 22, WHITE, .92); box(ctx, x + 52, ny + 18, 52, 52, 14, GREEN)
        text(ctx, app[:2].upper(), x + 78, ny + 53, BODY, 24, WHITE, True)
        text(ctx, app, x + 118, ny + 40, BODY, 22, GREY, True, "l"); text(ctx, msg, x + 118, ny + 74, BODY, 21, INK, True, "l")
        ctx.restore()
    if s.get("sticker"):  # yellow payoff sticker (cover style) over the phone's lower edge
        ctx.save(); q = popin(ctx, t, s.get("sticker_at", 0.9), x + w - 30, y + h - 20, 0.4)
        if q > 0:
            ctx.translate(x + w - 30, y + h - 20); ctx.rotate(0.12)
            sw_ = tw(ctx, s["sticker"], BODY, 56, True) + 80
            shadow(ctx, -sw_ / 2, -54, sw_, 108, 54, q, 18, 10)
            box(ctx, -sw_ / 2, -54, sw_, 108, 54, YEL, q); text(ctx, s["sticker"], 0, 19, BODY, 56, INK, True, alpha=q)
        ctx.restore()


def P_phone_footage(ctx, t, d, T, s):
    x, y, sw, sh, bw = 318, 320, 432, 768, 18
    ft = s.get("start", 0) + t * s.get("speed", 1.0)
    shadow(ctx, x, y, sw + 2 * bw, sh + 2 * bw, 58, 1, 44, 26); box(ctx, x, y, sw + 2 * bw, sh + 2 * bw, 58, (.08, .08, .1))
    ctx.save(); ctx.new_path(); rrect(ctx, x + bw, y + bw, sw, sh, 42); ctx.clip()
    ctx.set_source_surface(footage_surface(s["frames"], ft, sw, sh), x + bw, y + bw); ctx.paint(); ctx.restore()
    box(ctx, x + bw + sw / 2 - 60, y + bw + 12, 120, 32, 16, (.05, .05, .06))


def P_browser_footage(ctx, t, d, T, s):
    x, y, sw = 40, 390, 1000
    sh = int(s.get("height", 452)); bar = 70
    ft = s.get("start", 0) + t * s.get("speed", 1.0)
    shadow(ctx, x, y, sw, sh + bar, 26, 1, 40, 24); box(ctx, x, y, sw, sh + bar, 26, (.93, .93, .95))
    for j, c in enumerate([(1, .37, .35), (1, .74, .2), (.3, .85, .4)]):
        ctx.new_path(); ctx.arc(x + 34 + j * 30, y + 35, 9, 0, 2 * math.pi); fill(ctx, c)
    box(ctx, x + 150, y + 14, sw - 300, 42, 21, WHITE)
    text(ctx, s.get("url", "your-site.com"), x + sw / 2, y + 44, BODY, 26, (.35, .36, .42), True)
    ctx.save(); ctx.new_path(); ctx.rectangle(x, y + bar, sw, sh); ctx.clip()
    z = 1.0 + 0.08 * clamp(t / max(d, .1))
    ctx.translate(x + sw / 2, y + bar + sh / 2); ctx.scale(z, z); ctx.translate(-sw / 2, -sh / 2)
    ctx.set_source_surface(footage_surface(s["frames"], ft, sw, sh), 0, 0); ctx.paint(); ctx.restore()


def _panel_xform(ctx):
    ctx.translate(W / 2, 370); ctx.scale(0.84, 0.84); ctx.translate(-W / 2, -PY)


def _spinner(ctx, cx, cy, r, T, c=GREY, a=1.0):
    for k in range(12):
        ang = k / 12 * 2 * math.pi + int(T * 12) / 12 * 2 * math.pi
        ctx.new_path(); ctx.move_to(cx + math.cos(ang) * r * .55, cy + math.sin(ang) * r * .55)
        ctx.line_to(cx + math.cos(ang) * r, cy + math.sin(ang) * r)
        ctx.set_source_rgba(*c, a * (.15 + .85 * k / 11)); ctx.set_line_width(r * .2); ctx.set_line_cap(cairo.LINE_CAP_ROUND); ctx.stroke()


def _lost_search(ctx, t, d, T, s):
    """Rows option (fields "search" and/or "lost_file"): a search bar typing the query with a spinner that ends in
    search_result (e.g. "0 results"), above a big greyed file icon that cracks and gets a red cross when nothing is
    found, with the file name struck through and lost_sub under it. result_at (0-1 of the scene) sets the moment."""
    rt = d * s.get("result_at", .45); found = t >= rt
    if s.get("search"):
        bx, by, bw, bh = PX + 40, PY + 122, PW - 80, 96
        box(ctx, bx, by, bw, bh, 48, (.95, .95, .96))
        ctx.new_path(); ctx.arc(bx + 58, by + 44, 17, 0, 2 * math.pi); ctx.set_source_rgb(*GREY); ctx.set_line_width(6); ctx.stroke()
        ctx.new_path(); ctx.move_to(bx + 70, by + 57); ctx.line_to(bx + 84, by + 71); ctx.stroke()
        q, going = typed(s["search"], t, .1, 26)
        if going and int(T * 3) % 2 == 0: q += "|"
        text(ctx, q, bx + 110, by + 61, BODY, 38, INK, True, "l")
        if not found: _spinner(ctx, bx + bw - 55, by + bh / 2, 26, T, BLUE)
        else:
            lab = s.get("search_result", "0 results"); rq = clamp(eback(prog(t, rt, rt + .3)))
            lw_ = tw(ctx, lab, BODY, 30, True) + 44
            box(ctx, bx + bw - 20 - lw_, by + 22, lw_, 52, 26, RED, .14 * rq); text(ctx, lab, bx + bw - 20 - lw_ / 2, by + 58, BODY, 30, RED, True, alpha=rq)
    if s.get("lost_file") is not None:
        cx, cy, fw, fh = s.get("lost_x", W / 2), PY + 445, 200, 250; fx, fy = cx - fw / 2, cy - fh / 2; fold = 56
        sh_ = math.sin(t * 40) * 8 * (1 - prog(t, rt, rt + .35)) if found else 0
        ctx.save(); ctx.translate(sh_, 0)
        ctx.new_path(); ctx.move_to(fx, fy); ctx.line_to(fx + fw - fold, fy); ctx.line_to(fx + fw, fy + fold); ctx.line_to(fx + fw, fy + fh)
        ctx.line_to(fx, fy + fh); ctx.close_path(); ctx.set_source_rgb(.93, .93, .94); ctx.fill_preserve()
        ctx.set_source_rgb(.72, .72, .76); ctx.set_line_width(5); ctx.set_dash([16, 10]); ctx.stroke(); ctx.set_dash([])
        ctx.new_path(); ctx.move_to(fx + fw - fold, fy); ctx.line_to(fx + fw - fold, fy + fold); ctx.line_to(fx + fw, fy + fold); ctx.close_path(); fill(ctx, (.82, .82, .85))
        box(ctx, fx + 28, fy + fh - 92, fw - 56, 58, 12, (.70, .70, .74)); text(ctx, "PDF", cx, fy + fh - 47, BODY, 36, WHITE, True)
        if not found: _spinner(ctx, cx, fy + 95, 44, T, GREY)
        else:
            cq = eout(prog(t, rt, rt + .25))  # crack across the file + red cross badge
            pts = [(fx + 95, fy), (fx + 70, fy + 45), (fx + 112, fy + 82), (fx + 80, fy + 122), (fx + 108, fy + fh - 100)]
            n_ = 1 + int(cq * (len(pts) - 1))  # crack runs down the file
            ctx.new_path(); ctx.move_to(*pts[0])
            for px_, py_ in pts[1:n_]: ctx.line_to(px_, py_)
            ctx.set_source_rgb(.50, .50, .55); ctx.set_line_width(7); ctx.set_line_join(cairo.LINE_JOIN_MITER); ctx.stroke()
            bq = clamp(eback(prog(t, rt + .1, rt + .4)), 0, 1.2)
            if bq > 0:
                ctx.save(); ctx.translate(fx + fw - 6, fy + 18); ctx.scale(bq, bq)
                ctx.new_path(); ctx.arc(0, 0, 40, 0, 2 * math.pi); fill(ctx, RED)
                ctx.set_source_rgb(*WHITE); ctx.set_line_width(9); ctx.set_line_cap(cairo.LINE_CAP_ROUND)
                ctx.new_path(); ctx.move_to(-14, -14); ctx.line_to(14, 14); ctx.move_to(14, -14); ctx.line_to(-14, 14); ctx.stroke(); ctx.restore()
        ctx.restore()
        name = s["lost_file"]
        if name:
            w_ = text(ctx, name, W / 2, cy + fh / 2 + 70, BODY, 44, GREY if found else INK, True)
            if found: strike(ctx, W / 2 - w_ / 2 - 8, cy + fh / 2 + 55, w_ + 16, eout(prog(t, rt + .1, rt + .4)), RED, 6)
        if s.get("lost_sub"):
            text(ctx, s["lost_sub"], W / 2, cy + fh / 2 + 135, BODY, 40, RED, True, alpha=.65 + .35 * (.5 + .5 * math.sin(T * 6)))


def P_rows(ctx, t, d, T, s):
    """Card with rows: [label, old, new]. old may be ''. Great for cost/salary/before-after lists."""
    card(ctx, PX, PY, PW, PH, title=s.get("title"), tcol=colr(s.get("title_color", "ink")))
    if s.get("search") or s.get("lost_file") is not None: _lost_search(ctx, t, d, T, s)
    y0 = PY + 170
    if s.get("big"):
        text(ctx, s["big"], PX + 60, PY + 220, BODY, 58, INK, True, "l")
        if s.get("big_sub"):
            on = .5 + .5 * math.sin(T * 6)
            ctx.new_path(); ctx.arc(PX + 72, PY + 270, 12, 0, 2 * math.pi); fill(ctx, GREEN, .5 + .5 * on)
            text(ctx, s["big_sub"], PX + 96, PY + 282, BODY, 32, GREEN, True, "l")
        y0 = PY + 400
    rows = s.get("rows", [])
    for k, row in enumerate(rows):
        lab, old, new = (row + ["", ""])[:3]
        t0 = 0.3 + k * (min(0.9, (d * 0.6) / max(1, len(rows))))
        q = eout(prog(t, t0, t0 + .35)); yy = y0 + k * 95
        text(ctx, lab, PX + 60, yy, BODY, 38, GREY if old else INK, True, "l", q)
        if old:
            w = text(ctx, old, PX + 400, yy, BODY, 38, (.6, .6, .64), True, "l", q)
            st = eout(prog(t, t0 + .35, t0 + .65))
            strike(ctx, PX + 395, yy - 12, w + 10, st, RED, 5)
            text(ctx, new, PX + PW - 60, yy, BODY, 42, GREEN, True, "r", st)
        else:
            # optional: value_color / value_size (e.g. big grey "?" for unknown values)
            text(ctx, new, PX + PW - 60, yy + (s.get("value_size", 38) - 38) * .3, BODY, s.get("value_size", 38),
                 colr(s.get("value_color", "green")), True, "r", q)
        ctx.new_path(); ctx.rectangle(PX + 60, yy + 30, PW - 120, 2); fill(ctx, LINE, q)
    if s.get("note"):
        q = eback(prog(t, d * .5, d * .5 + .35))
        if q > 0:
            box(ctx, PX + 60, PY + PH - 190, tw(ctx, s["note"], BODY, 32, True) + 80, 70, 35, ORANGE, clamp(q) * .15)
            text(ctx, s["note"], PX + 95, PY + PH - 143, BODY, 32, (.75, .35, .22), True, "l", clamp(q))
    if s.get("stamp"):
        sx_, sy_ = s.get("stamp_xy", [PX + PW - 250, PY + PH - 110])
        stamp(ctx, t, d * s.get("stamp_at", .45), sx_, sy_, s["stamp"], colr(s.get("stamp_color", "green")), s.get("stamp_size", 110), -.12)


def P_compare(ctx, t, d, T, s):
    """Left (old way, gets crossed) vs right (new way, timer fills)."""
    card(ctx, PX, PY, PW, PH, title=s.get("title"), tcol=INK)
    L, R = s["left"], s["right"]
    x0 = PX + 50
    text(ctx, L["label"], x0 + 170, PY + 170, BODY, 44, INK, True)
    for k in range(3):
        ctx.save(); q = popin(ctx, t, 0.3 + k * .25, x0 + 60 + k * 110, PY + 300)
        if q > 0:
            cx, cy = x0 + 60 + k * 110, PY + 300
            box(ctx, cx - 45, cy - 55, 90, 110, 14, WHITE, q); ctx.new_path(); rrect(ctx, cx - 45, cy - 55, 90, 110, 14)
            ctx.set_source_rgb(*LINE); ctx.set_line_width(3); ctx.stroke()
            box(ctx, cx - 45, cy - 55, 90, 30, 10, RED, q); text(ctx, str(k + 1), cx, cy + 35, BODY, 50, INK, True, alpha=q)
        ctx.restore()
    w = text(ctx, L["value"], x0 + 170, PY + 480, HEAD, 70, GREY)
    strike(ctx, x0 + 170 - w / 2 - 10, PY + 458, w + 20, eout(prog(t, 1.6, 2.0)), RED, 9)
    x1 = PX + PW / 2 + 20; q = eout(prog(t, d * .45, d * .45 + .4)); cx, cy = x1 + 180, PY + 300
    text(ctx, R["label"], cx, PY + 170, BODY, 44, GREEN, True, alpha=q)
    ctx.new_path(); ctx.arc(cx, cy, 90, 0, 2 * math.pi); ctx.set_source_rgba(*LINE, q); ctx.set_line_width(14); ctx.stroke()
    pp = clamp((t - d * .45) / (d * .4))
    if pp > 0:
        ctx.set_line_cap(cairo.LINE_CAP_ROUND); ctx.new_path(); ctx.arc(cx, cy, 90, -math.pi / 2, -math.pi / 2 + 2 * math.pi * pp)
        ctx.set_source_rgb(*GREEN); ctx.stroke()
    secs = int(pp * R.get("timer_seconds", 108))
    text(ctx, f"{secs // 60:02d}:{secs % 60:02d}", cx, cy + 18, BODY, 48, INK, True, alpha=q)
    text(ctx, R["value"], cx, PY + 480, HEAD, 70, GREEN, alpha=q)
    ctx.new_path(); ctx.rectangle(PX + PW / 2, PY + 130, 3, 360); fill(ctx, LINE)
    if pp >= 1: badge(ctx, cx + 80, cy - 80, 30)
    if s.get("stamp"): stamp(ctx, t, d * .9, W / 2, PY + 600, s["stamp"], GREEN, 80, -.05)


def P_prompt(ctx, t, d, T, s):
    """AI chat prompt typed, then result cards (text or colour swatches)."""
    card(ctx, PX, PY, PW, PH, title=s.get("title", "Claude"), tcol=ORANGE)
    rdy = 0  # optional "prompt_lines" (explicit lines, taller box), "prompt_size", "prompt_cps"
    if s.get("prompt_lines"):
        pls = s["prompt_lines"]; psz = s.get("prompt_size", 30); lh = psz * 1.2; bh = 34 + len(pls) * lh
        box(ctx, PX + 30, PY + 120, PW - 60, bh, 30, (.96, .95, .93)); rdy = max(0, PY + 120 + bh + 20 - (PY + 270))
        n = int(max(0, t - .2) * s.get("prompt_cps", 30))
        for k, ln in enumerate(pls):
            text(ctx, ln[:max(0, n)], PX + 60, PY + 120 + 9 + lh * (k + 1), BODY, psz, INK, True, "l"); n -= len(ln) + 1
    else:
        box(ctx, PX + 30, PY + 120, PW - 60, 110, 30, (.96, .95, .93))
        full = s["prompt"]; cut = full.rfind(" ", 0, 21) if len(full) > 21 else len(full)
        typ, going = typed(full, t, .2, 30)
        for k, ln in enumerate([typ[:cut], typ[cut:].lstrip()]):
            text(ctx, ln, PX + 60, PY + 165 + k * 46, BODY, 36, INK, True, "l")
    for k, it in enumerate(s.get("results", [])[:3]):
        t0 = 1.6 + k * 1.0; y = PY + 270 + rdy + k * 160
        ctx.save(); q = popin(ctx, t, t0, W / 2, y + 65)
        if q > 0:
            box(ctx, PX + 30, y, PW - 60, 135, 26, WHITE); ctx.new_path(); rrect(ctx, PX + 30, y, PW - 60, 135, 26)
            ctx.set_source_rgb(*LINE); ctx.set_line_width(3); ctx.stroke()
            text(ctx, it["label"], PX + 70, y + 48, BODY, 26, GREY, True, "l")
            if it.get("colors"):
                for j, c in enumerate(it["colors"][:6]):
                    r = eback(prog(t, t0 + .2 + j * .1, t0 + .45 + j * .1))
                    if r > 0:
                        ctx.new_path(); ctx.arc(PX + 100 + j * 95, y + 95, 32 * clamp(r, 0, 1.3), 0, 2 * math.pi)
                        ctx.set_source_rgb(*colr(c)); ctx.fill_preserve(); ctx.set_source_rgb(*LINE); ctx.set_line_width(2); ctx.stroke()
            else:
                text(ctx, it["value"], PX + 70, y + 104, BODY, 40, INK, True, "l")
            badge(ctx, PX + PW - 90, y + 68, 26)
        ctx.restore()


def P_map(ctx, t, d, T, s):
    card(ctx, PX, PY, PW, PH)
    ctx.save(); ctx.new_path(); rrect(ctx, PX, PY, PW, PH, 30); ctx.clip()
    ctx.rectangle(PX, PY, PW, PH); fill(ctx, (.93, .94, .91))
    ctx.rectangle(PX + 520, PY + 420, 260, 200); fill(ctx, (.78, .90, .74))
    ctx.new_path(); ctx.move_to(PX, PY + 600); ctx.curve_to(PX + 300, PY + 520, PX + 500, PY + 760, PX + 860, PY + 680)
    ctx.set_source_rgb(.68, .83, .96); ctx.set_line_width(46); ctx.stroke(); ctx.set_source_rgb(1, 1, 1)
    for k in range(5):
        ctx.set_line_width(26 if k % 2 == 0 else 16)
        ctx.new_path(); ctx.move_to(PX, PY + 140 + k * 140); ctx.line_to(PX + PW, PY + 110 + k * 150); ctx.stroke()
        ctx.new_path(); ctx.move_to(PX + 120 + k * 180, PY); ctx.line_to(PX + 80 + k * 190, PY + PH); ctx.stroke()
    sc = (t * .8) % 1
    ctx.new_path(); ctx.arc(W / 2, PY + 420, 40 + sc * 420, 0, 2 * math.pi); ctx.set_source_rgba(*BLUE, .35 * (1 - sc)); ctx.set_line_width(6); ctx.stroke()
    ctx.restore()
    box(ctx, PX + 30, PY + 30, PW - 60, 90, 45, WHITE)
    q_, _ = typed(s.get("query", "search"), t, .3, 30); text(ctx, q_, PX + 130, PY + 87, BODY, 34, INK, True, "l")
    spots = [(260, 560), (720, 520), (470, 760), (300, 900), (800, 880)]
    for k, pin in enumerate(s.get("pins", [])[:5]):
        name, hit = (pin + [True])[:2]; px, py = spots[k]
        ctx.save(); q = popin(ctx, t, .8 + k * .4, px, py, .35)
        if q > 0:
            c = RED if hit else GREY; ctx.translate(px, py)
            ctx.new_path(); ctx.move_to(0, 0); ctx.curve_to(-30, -40, -30, -70, 0, -72); ctx.curve_to(30, -70, 30, -40, 0, 0); fill(ctx, c)
            ctx.new_path(); ctx.arc(0, -50, 10, 0, 2 * math.pi); fill(ctx, WHITE)
            w = tw(ctx, name, BODY, 26, True) + 30; box(ctx, -w / 2, 8, w, 44, 22, WHITE); text(ctx, name, 0, 39, BODY, 26, INK, True)
        ctx.restore()
    if s.get("result"):
        ctx.save(); q = popin(ctx, t, 3.2, W / 2, PY + PH - 70)
        if q > 0:
            box(ctx, W / 2 - 250, PY + PH - 115, 500, 90, 45, GREEN); text(ctx, s["result"], W / 2, PY + PH - 57, BODY, 38, WHITE, True)
        ctx.restore()


def P_email(ctx, t, d, T, s):
    # optional timing fields: swap_at, bad_stamp_at, body_delay, type_cps, line_gap, good_stamp_at (s, scene-local)
    swap = s.get("swap_at", d * .40)
    if t < swap + .3:
        o = eout(prog(t, swap, swap + .3)); ctx.save(); ctx.translate(-o * 900, 0); ctx.rotate(-o * .1)
        card(ctx, PX, PY + 40, PW, 560, title=s.get("bad_title", "Generic blast · to 5,000 people"), tcol=GREY)
        for k, ln in enumerate(s.get("bad_lines", [])[:4]):
            text(ctx, ln, PX + 50, PY + 220 + k * 70, BODY, 38, INK, alpha=.8, align="l")
        stamp(ctx, t, s.get("bad_stamp_at", .7), W / 2 + 120, PY + 420, s.get("bad_stamp", "SPAM"), RED, 110); ctx.restore()
    if t > swap:
        q = eout(prog(t, swap, swap + .4)); ctx.save(); ctx.translate((1 - q) * 800, 0)
        card(ctx, PX, PY, PW, PH, title="New message", tcol=(.85, .25, .22))
        for k, (l, v) in enumerate([("To", s.get("to", "")), ("Subject", s.get("subject", ""))]):
            yy = PY + 150 + k * 80; text(ctx, l, PX + 40, yy, BODY, 30, GREY, True, "l"); text(ctx, v, PX + 170, yy, BODY, 30, INK, True, "l")
            ctx.new_path(); ctx.rectangle(PX + 40, yy + 24, PW - 80, 2); fill(ctx, LINE)
        st = swap + s.get("body_delay", .5)
        for k, ln in enumerate(s.get("body", [])[:4]):
            sub, _ = typed(ln, t, st + k * s.get("line_gap", .75), s.get("type_cps", 48)); text(ctx, sub, PX + 40, PY + 360 + k * 62, BODY, 36, INK, align="l")
        box(ctx, PX + 40, PY + PH - 120, 170, 76, 38, BLUE); text(ctx, "Send", PX + 125, PY + PH - 70, BODY, 34, WHITE, True)
        stamp(ctx, t, s.get("good_stamp_at", st + 2.2), PX + PW - 230, PY + PH - 90, s.get("good_stamp", "PERSONAL"), GREEN, 78, -.1)
        ctx.restore()


def wrap(ctx, s, maxw, fam=BODY, size=30, bold=False):
    lines, cur = [], ""
    for w_ in s.split():
        nxt = (cur + " " + w_).strip()
        if cur and tw(ctx, nxt, fam, size, bold) > maxw: lines.append(cur); cur = w_
        else: cur = nxt
    if cur: lines.append(cur)
    return lines


def _input_bar(ctx, t, x, y, w, txt, send_t=None):
    """Chat input bar with a green send button; send_t pulses the button."""
    box(ctx, x, y, w - 110, 84, 42, (.95, .95, .96))
    if txt: text(ctx, txt, x + 36, y + 54, BODY, 32, INK, True, "l")
    else: text(ctx, "Message", x + 36, y + 54, BODY, 32, (.7, .7, .74), False, "l")
    cx, cy = x + w - 42, y + 42; pr = 0
    if send_t is not None: pr = clamp(1 - abs(t - send_t) / .25)
    if send_t is not None and 0 <= t - send_t < .5:
        ring = prog(t, send_t, send_t + .5)
        ctx.new_path(); ctx.arc(cx, cy, 42 + 40 * ring, 0, 2 * math.pi); ctx.set_source_rgba(*GREEN, .5 * (1 - ring)); ctx.set_line_width(8); ctx.stroke()
    ctx.new_path(); ctx.arc(cx, cy, 42 * (1 - .12 * pr), 0, 2 * math.pi); fill(ctx, GREEN)
    ctx.new_path(); ctx.move_to(cx - 16, cy - 18); ctx.line_to(cx + 20, cy); ctx.line_to(cx - 16, cy + 18); ctx.line_to(cx - 9, cy)
    ctx.close_path(); fill(ctx, WHITE)


def P_inbox(ctx, t, d, T, s):
    card(ctx, PX, PY, PW, PH, title=s.get("title", "Inbox · Replies"), tcol=BLUE)
    cols = [(.55, .55, .6), (.85, .35, .3), (.5, .35, .8), (.2, .55, .8)]
    yy = PY + 130
    hot_t = [r_[3] for r_ in s.get("replies", [])[:3] if len(r_) > 3 and len(r_) > 2 and r_[2]]
    dim_at = max([1.9] + [h_ + .4 for h_ in hot_t])  # dim the other rows only once the late reply is in
    for k, rep in enumerate(s.get("replies", [])[:3]):
        who, msg, hot = (rep + [False])[:3]; t0 = rep[3] if len(rep) > 3 else .2 + k * .4; q = eout(prog(t, t0, t0 + .35))
        ml = wrap(ctx, msg, PW - 200, BODY, 30)[:3]; extra = 38 * (len(ml) - 1)
        if q <= 0: yy += 150 + extra; continue
        dim = 1 if hot else 1 - .55 * eout(prog(t, dim_at, dim_at + .4))
        ctx.save(); ctx.translate((1 - q) * 200, 0)
        avatar(ctx, PX + 80, yy + 55, 38, who[0].upper(), cols[(k + (0 if not hot else 1)) % 4], q * dim)
        text(ctx, who, PX + 140, yy + 42, BODY, 30, INK, True, "l", q * dim)
        for j, ln in enumerate(ml): text(ctx, ln, PX + 140, yy + 86 + 38 * j, BODY, 30, GREY, alpha=q * dim, align="l")
        if hot:
            r = clamp(eback(prog(t, max(1.9, t0 + .4) + k * .15, max(1.9, t0 + .4) + .35 + k * .15)))
            if r > 0:
                lab = s.get("hot_label", "Interested"); bw = max(190, tw(ctx, lab, BODY, 26, True) + 44)
                box(ctx, PX + PW - 40 - bw, yy + 10, bw, 46, 23, GREEN, r * .15)
                text(ctx, lab, PX + PW - 40 - bw / 2, yy + 43, BODY, 26, GREEN, True, alpha=r)
        ctx.new_path(); ctx.rectangle(PX + 40, yy + 128 + extra, PW - 80, 2); fill(ctx, LINE, q); ctx.restore()
        yy += 150 + extra
    if s.get("input") is not None:  # typed text in the chat box, cleared when it is sent
        ia, st_ = s.get("input_at", .5), s.get("send_at", 1.3)
        txt = typed(s["input"], t, ia, 14)[0] if t < st_ else ""
        _input_bar(ctx, t, PX + 40, PY + PH - 124, PW - 80, txt, st_)
    m = s.get("meeting")
    if m:
        cx, cy = W / 2, PY + 610; ctx.save(); q = popin(ctx, t, d * .6, cx, cy, .45)
        if q > 0:
            x0 = PX + 60; shadow(ctx, x0, cy - 110, PW - 120, 220, 26); box(ctx, x0, cy - 110, PW - 120, 220, 26, WHITE)
            box(ctx, x0 + 30, cy - 80, 140, 160, 20, (.85, .25, .22))
            text(ctx, m.get("day", "THU"), x0 + 100, cy - 30, BODY, 30, WHITE, True); text(ctx, m.get("date", "18"), x0 + 100, cy + 50, BODY, 80, WHITE, True)
            text(ctx, m.get("title", "Meeting booked"), x0 + 200, cy - 20, BODY, 46, INK, True, "l")
            text(ctx, m.get("sub", ""), x0 + 200, cy + 35, BODY, 28, GREY, True, "l"); badge(ctx, x0 + PW - 190, cy - 20, 30)
        ctx.restore()


def _icon(ctx, k, cx, cy, c):
    ctx.new_path(); ctx.set_source_rgb(*c); ctx.set_line_width(7); ctx.set_line_join(cairo.LINE_JOIN_ROUND)
    if k % 3 == 0:
        rrect(ctx, cx - 40, cy - 30, 80, 52, 6); ctx.stroke(); ctx.move_to(cx - 52, cy + 32); ctx.line_to(cx + 52, cy + 32); ctx.stroke()
    elif k % 3 == 1:
        ctx.rectangle(cx - 30, cy - 40, 60, 80); ctx.stroke()
        for r_ in range(3):
            for c_ in range(2):
                ctx.rectangle(cx - 18 + c_ * 24, cy - 28 + r_ * 22, 12, 10); ctx.fill()
    else:
        ctx.move_to(cx, cy - 46); ctx.curve_to(cx + 30, cy - 20, cx + 24, cy + 20, cx + 16, cy + 30); ctx.line_to(cx - 16, cy + 30)
        ctx.curve_to(cx - 24, cy + 20, cx - 30, cy - 20, cx, cy - 46); ctx.stroke(); ctx.new_path(); ctx.arc(cx, cy - 8, 9, 0, 2 * math.pi); ctx.fill()


def P_roles(ctx, t, d, T, s):
    """Up to 3 audience cards: [title, subtitle, colour], then a stamp."""
    for k, it in enumerate(s.get("items", [])[:3]):
        title, sub, c = (it + ["", "blue"])[:3]; c = colr(c); y = PY + 20 + k * 200
        ctx.save(); q = popin(ctx, t, .1 + k * .5, W / 2, y + 85)
        if q > 0:
            card(ctx, PX, y, PW, 170, r=26); box(ctx, PX + 30, y + 25, 120, 120, 26, c, .12); _icon(ctx, k, PX + 90, y + 85, c)
            text(ctx, title, PX + 180, y + 82, BODY, 52, INK, True, "l"); text(ctx, sub, PX + 180, y + 128, BODY, 30, GREY, True, "l")
        ctx.restore()
    if s.get("stamp"): stamp(ctx, t, d * .58, W / 2, PY + 690, s["stamp"], RED, 84, -.06)


def P_grid(ctx, t, d, T, s):
    """2x2 grid of mini website/product cards: {title, sub, bg, fg, accent}.
    Optional: sub_size (default 22), center_last (3 items: the 3rd card centred on the bottom row),
    highlight (index of the winning card: yellow ring + tick, drawn slightly larger),
    card_h (default 330), title_size (default 46), title_font ("head" = display font), and per item "lines"
    (preview lines on a white inner card, e.g. an answer preview; line_size default 36)."""
    gw, gh = 410, s.get("card_h", 330)
    items = s.get("items", [])[:4]; ss = s.get("sub_size", 22); hi = s.get("highlight")
    for k, it in enumerate(items):
        bg, fg, ac = colr(it.get("bg", "#124F52")), colr(it.get("fg", "#FFFFFF")), colr(it.get("accent", "#FF8A5B"))
        x = PX + 10 + (k % 2) * (gw + 20); y = PY + 10 + (k // 2) * (gh + 30)
        if s.get("center_last") and len(items) == 3 and k == 2: x = W / 2 - gw / 2; y += 45
        ctx.save(); q = popin(ctx, t, .15 + k * .7, x + gw / 2, y + gh / 2, .45)
        if q > 0:
            if k == hi:
                sc = 1.08; ctx.translate(x + gw / 2, y + gh / 2); ctx.scale(sc, sc); ctx.translate(-(x + gw / 2), -(y + gh / 2))
            shadow(ctx, x, y, gw, gh, 24, 1, 20, 12); box(ctx, x, y, gw, gh, 24, bg)
            box(ctx, x + 20, y + 20, 60, 12, 6, fg, .6); box(ctx, x + gw - 90, y + 16, 70, 22, 11, ac)
            tf = HEAD if s.get("title_font") == "head" else SERIF; tsz = s.get("title_size", 46)
            if s.get("title_size") or s.get("fit_title"):  # optional: shrink a long title to fit the card
                tsz = min(tsz, tsz * (gw - 40) / max(1, tw(ctx, it.get("title", ""), tf, tsz, True)))
            if it.get("lines"):  # optional preview mode: big title + sub at the top, preview lines on a white inner card
                text(ctx, it.get("title", ""), x + gw / 2, y + 60 + tsz * .9, tf, tsz, fg, True)
                text(ctx, it.get("sub", ""), x + gw / 2, y + 60 + tsz * .9 + ss + 22, BODY, ss, ac, True)
                iy = y + 60 + tsz * .9 + ss + 60; ls_ = s.get("line_size", 36)
                box(ctx, x + 20, iy, gw - 40, y + gh - 24 - iy, 20, WHITE, .96)
                for j, ln in enumerate(it["lines"][:4]):
                    lq = eout(prog(t, .15 + k * .7 + .35 + j * .25, .15 + k * .7 + .6 + j * .25))
                    for m_, wl in enumerate(wrap(ctx, ln, gw - 90, BODY, ls_, True)[:2]):
                        text(ctx, wl, x + gw / 2, iy + 30 + ls_ + j * ls_ * 2.6 + m_ * ls_ * 1.15, BODY, ls_, INK, True, alpha=lq)
            else:
                ty = y + gh * (.52 if ss == 22 else .46); text(ctx, it.get("title", ""), x + gw / 2, ty, tf, tsz, fg, True)
                text(ctx, it.get("sub", ""), x + gw / 2, ty + (40 if ss == 22 else ss + 26), BODY, ss, ac, True)
                box(ctx, x + gw / 2 - 60, y + gh - 62, 120, 36, 18, ac)
            if k == hi:
                ctx.new_path(); rrect(ctx, x - 8, y - 8, gw + 16, gh + 16, 30); ctx.set_source_rgb(*YEL); ctx.set_line_width(10); ctx.stroke()
                bq = eback(prog(t, .15 + k * .7 + .35, .15 + k * .7 + .7))
                if bq > 0:
                    ctx.save(); ctx.translate(x + gw - 6, y + 6); ctx.scale(bq, bq); badge(ctx, 0, 0, 40); ctx.restore()
        ctx.restore()
    if s.get("stamp"): stamp(ctx, t, d * .72, W / 2, PY + 700, s["stamp"], RED, 90, -.06)


def P_code_cost(ctx, t, d, T, s):
    card(ctx, PX, PY, PW, 300, title=s.get("title", "Fees"), tcol=INK)
    q = eout(prog(t, .2, .5)); w = text(ctx, s.get("old", "Rs 50,000"), PX + 60, PY + 220, HEAD, 80, GREY, align="l", alpha=q)
    st = eout(prog(t, .6, .9)); strike(ctx, PX + 50, PY + 190, w + 20, st, RED, 10)
    if st > 0: text(ctx, s.get("new", "Rs 0"), PX + PW - 60, PY + 220, HEAD, 90, GREEN, align="r", alpha=st)
    y2 = PY + 340; r = eout(prog(t, d * .45, d * .45 + .35))
    ctx.save(); ctx.translate(0, (1 - r) * 60); shadow(ctx, PX, y2, PW, 400, 30, r); box(ctx, PX, y2, PW, 400, 30, (.12, .13, .17), r)
    for j, c in enumerate([(1, .37, .35), (1, .74, .2), (.3, .85, .4)]):
        ctx.new_path(); ctx.arc(PX + 44 + j * 34, y2 + 40, 10, 0, 2 * math.pi); ctx.set_source_rgba(*c, r); ctx.fill()
    text(ctx, "index.html", PX + PW / 2, y2 + 50, MONO, 28, (.6, .62, .7), alpha=r)
    if int(T * 2.5) % 2 == 0: ctx.new_path(); ctx.rectangle(PX + 100, y2 + 108, 4, 40); fill(ctx, (.9, .9, .95), r)
    text(ctx, s.get("code_line", "0 lines of code"), PX + PW / 2, y2 + 300, HEAD, 80, WHITE, alpha=r); ctx.restore()
    if s.get("stamp"): stamp(ctx, t, d * .8, PX + PW - 230, y2 + 120, s["stamp"], GREEN, 70, -.1)


def P_reveal(ctx, t, d, T, s):
    """Mystery '? ? ?' until reveal_t (seconds into the scene), then the name pops with a burst."""
    tr = s.get("_reveal_t", d * .4)
    card(ctx, PX, PY, PW, PH, title=s.get("path", "claude") + (("  ›  " + ("???" if t < tr else s.get("slug", ""))) if s.get("slug") else ""), tcol=INK)
    if t < tr:
        text(ctx, "? ? ?", W / 2, PY + 400, BODY, 190, (.8, .8, .82), True, alpha=.6 + .4 * (.5 + .5 * math.sin(t * 10))); return
    k_t = t - tr; cy = PY + 330
    for k in range(16):
        a = k / 16 * 2 * math.pi; r0 = 140 + eout(clamp(k_t / .6)) * 360; al = clamp(1 - k_t / .7)
        ctx.new_path(); ctx.move_to(W / 2 + math.cos(a) * r0 * .7, cy + math.sin(a) * r0 * .7); ctx.line_to(W / 2 + math.cos(a) * r0, cy + math.sin(a) * r0)
        ctx.set_source_rgba(*(YEL if k % 2 else GREEN), al); ctx.set_line_width(10); ctx.stroke()
    lines = s.get("name_lines", ["NAME"])
    size = 150 if len(lines) > 1 else 170
    for k, ln in enumerate(lines[:2]):
        p = eback(prog(k_t, k * .12, .4 + k * .12))
        if p > 0:
            c = colr(s.get("colors", ["ink", "green"])[k % 2])
            text(ctx, ln, W / 2, PY + (290 if len(lines) > 1 else 380) + k * 150 + (1 - p) * 60, HEAD, size, c, alpha=clamp(p))
    p = eout(prog(k_t, .5, .8))
    if s.get("sub"):
        w = tw(ctx, s["sub"], BODY, 38, True) + 80
        box(ctx, W / 2 - w / 2, PY + 500, w, 74, 37, ORANGE, p * .15); text(ctx, s["sub"], W / 2, PY + 550, BODY, 38, (.75, .35, .22), True, alpha=p)
    chips = s.get("chips", [])[:3]; cc = [GREEN, BLUE, RED]
    for k, lab in enumerate(chips):
        q = clamp(eback(prog(k_t, .8 + k * .12, 1.1 + k * .12)))
        if q > 0:
            cx = W / 2 + (k - (len(chips) - 1) / 2) * 280
            box(ctx, cx - 125, PY + 610, 250, 72, 36, cc[k], q * .13); text(ctx, lab, cx, PY + 658, BODY, 32, cc[k], True, alpha=q)


def P_cta(ctx, t, d, T, s):
    kw = s.get("keyword", "LINK")
    card(ctx, PX, PY, PW, PH, title="Comments", tcol=INK)
    cm = s.get("comments", [["aman.builds", "bhai ye kaise kiya??"], ["neha.design", kw], ["rohit.agency", kw]])
    cols = [(.85, .5, .3), (.5, .35, .8), (.2, .55, .8)]
    for k, (u, m) in enumerate(cm[:3]):
        q = eout(prog(t, .2 + k * .35, .5 + k * .35)); yy = PY + 150 + k * 120
        avatar(ctx, PX + 75, yy + 25, 32, u[0].upper(), cols[k], q)
        text(ctx, u, PX + 130, yy + 15, BODY, 28, GREY, True, "l", q); text(ctx, m, PX + 130, yy + 55, BODY, 34, INK, True, "l", q)
    yb = PY + 540; box(ctx, PX + 30, yb, PW - 60, 96, 48, (.95, .95, .96))
    sub, going = typed(kw, t, 1.3, 7)
    if going and int(T * 3) % 2 == 0: sub += "|"
    text(ctx, sub or "Add a comment...", PX + 80, yb + 62, BODY, 38, INK if sub else GREY, True, "l")
    text(ctx, "Post", PX + PW - 90, yb + 62, BODY, 36, BLUE if t > 2.3 else GREY, True, "r")


def P_cta_overlay(ctx, t, d, T, s):
    q = eback(prog(t, d * .4, d * .4 + .45))
    if q <= 0 or (t > d - .3 and not s.get("no_slide_out")): return  # gone before the panel slides out
    # sits over the comment box at the bottom of the comments card, so no comment is covered
    y0 = 710 + (1 - clamp(q)) * 120
    shadow(ctx, 130, y0 + 120, 820, 150, 34); box(ctx, 130, y0 + 120, 820, 150, 34, WHITE)
    g = cairo.LinearGradient(170, 0, 270, 0); g.add_color_stop_rgb(0, .98, .55, .2); g.add_color_stop_rgb(1, .8, .2, .65)
    ctx.new_path(); rrect(ctx, 165, y0 + 150, 90, 90, 24); ctx.set_source(g); ctx.fill()
    if s.get("route") == "manychat":  # link sent by DM only when ManyChat is set up
        text(ctx, "DM", 210, y0 + 208, BODY, 34, WHITE, True); text(ctx, "New message", 285, y0 + 180, BODY, 28, GREY, True, "l")
    else:  # comment_reply route: a public reply under the viewer's comment
        text(ctx, "Reply", 210, y0 + 204, BODY, 25, WHITE, True); text(ctx, "Replied to your comment", 285, y0 + 180, BODY, 28, GREY, True, "l")
    text(ctx, s.get("dm", "Ye raha tumhara link"), 285, y0 + 228, BODY, 36, INK, True, "l")

def P_chat(ctx, t, d, T, s):
    """A chat showing how a quick reply is used: customer asks, '/' typed, the list of quick replies opens,
    one is picked, its text fills the input box, then send. Fields: title, customer, list [[shortcut, preview]] x<=4,
    pick (index), reply (full text), steps x<=3, label, times {slash, list, pick, fill, send} in seconds."""
    if s.get("question"): return _chat_question(ctx, t, d, T, s)
    if s.get("messages"): return _chat_thread(ctx, t, d, T, s)
    tm = {"slash": .1 * d, "list": .25 * d, "pick": .5 * d, "fill": .6 * d, "send": .78 * d}; tm.update(s.get("times", {}))
    card(ctx, PX, PY, PW, PH, title=s.get("title", "Customer chat"), tcol=GREEN)
    # step pills
    steps = s.get("steps", [])[:3]; act = 0 if t < tm["pick"] else 1 if t < tm["send"] else 2
    pw_ = (PW - 80 - 20 * (len(steps) - 1)) / max(1, len(steps))
    for k, st in enumerate(steps):
        x0 = PX + 40 + k * (pw_ + 20); on = k == act
        done = k < act
        box(ctx, x0, PY + 112, pw_, 62, 31, GREEN if on else (.93, .96, .94) if done else (.95, .95, .96))
        text(ctx, f"{k + 1}  {st}", x0 + pw_ / 2, PY + 154, BODY, 30, WHITE if on else GREEN if done else GREY, True)
    # customer bubble
    q = eout(prog(t, 0, .3)); cm = s.get("customer", "")
    if cm and q > 0:
        w_ = tw(ctx, cm, BODY, 32, True) + 60
        box(ctx, PX + 40, PY + 200, w_, 78, 26, (.94, .94, .95), q); text(ctx, cm, PX + 70, PY + 250, BODY, 32, INK, True, "l", q)
    # sent bubble (after send)
    rp = eout(prog(t, tm["send"], tm["send"] + .3)); rl = wrap(ctx, s.get("reply", ""), PW - 240, BODY, 30, True)[:3]
    if rp > 0:
        bh = 40 + 40 * len(rl) + 30; bw = max(tw(ctx, ln, BODY, 30, True) for ln in rl) + 70
        bx = PX + PW - 40 - bw; by = PY + 300 + (1 - rp) * 360
        box(ctx, bx, by, bw, bh, 26, (.86, .97, .88), rp)
        for j, ln in enumerate(rl): text(ctx, ln, bx + 34, by + 58 + 40 * j, BODY, 30, INK, True, "l", rp)
        check(ctx, bx + bw - 58, by + bh - 24, 18, BLUE, 4, rp); check(ctx, bx + bw - 42, by + bh - 24, 18, BLUE, 4, rp)
        if s.get("label"):
            text(ctx, s["label"], bx + 34, by + bh - 16, BODY, 22, GREY, True, "l", rp)
    # quick reply list above the input
    items = s.get("list", [])[:4]; pick = s.get("pick", 0)
    lo = eout(prog(t, tm["list"], tm["list"] + .25)) * (1 - prog(t, tm["fill"], tm["fill"] + .15))
    if lo > 0 and items:
        lh = 82; lx, ly = PX + 40, PY + PH - 140 - lh * len(items) - 20
        ctx.save(); ctx.translate(0, (1 - lo) * 40)
        shadow(ctx, lx, ly, PW - 80, lh * len(items) + 16, 22, lo, 18, 8); box(ctx, lx, ly, PW - 80, lh * len(items) + 16, 22, WHITE, lo)
        for k, (sc, pv) in enumerate(items):
            yy = ly + 8 + k * lh; hi = prog(t, tm["pick"], tm["pick"] + .15) if k == pick else 0
            if hi > 0: box(ctx, lx + 8, yy, PW - 96, lh - 6, 16, GREEN, .18 * hi * lo)
            text(ctx, sc, lx + 32, yy + 52, BODY, 34, GREEN, True, "l", lo)
            text(ctx, pv, lx + 260, yy + 52, BODY, 28, GREY, False, "l", lo)
            if k == pick and 0 <= t - tm["pick"] < .45:  # tap ring
                rg = prog(t, tm["pick"], tm["pick"] + .45)
                ctx.new_path(); ctx.arc(lx + PW - 160, yy + 38, 20 + 40 * rg, 0, 2 * math.pi)
                ctx.set_source_rgba(*GREEN, .6 * (1 - rg) * lo); ctx.set_line_width(7); ctx.stroke()
        ctx.restore()
    # input box: '/' typed, then the picked reply fills it, then it is sent
    if t < tm["slash"]: txt = ""
    elif t < tm["fill"]: txt = "/"
    elif t < tm["send"]:
        full = s.get("reply", ""); txt = full
        while tw(ctx, txt + "...", BODY, 32, True) > PW - 260 and len(txt) > 4: txt = txt[:-1]
        if txt != full: txt = txt.rstrip() + "..."
    else: txt = ""
    _input_bar(ctx, t, PX + 40, PY + PH - 124, PW - 80, txt, tm["send"])
    if tm["fill"] <= t < tm["send"] + .2 and s.get("fill_note"):
        fq = eback(prog(t, tm["fill"], tm["fill"] + .3)) * (1 - prog(t, tm["send"], tm["send"] + .2))
        w_ = tw(ctx, s["fill_note"], BODY, 26, True) + 40
        box(ctx, PX + 60, PY + PH - 180, w_, 46, 23, ORANGE, .15 * clamp(fq))
        text(ctx, s["fill_note"], PX + 80, PY + PH - 148, BODY, 26, (.75, .35, .22), True, "l", clamp(fq))



def _chat_thread(ctx, t, d, T, s):
    """Chat variant (P_chat with a "messages" field): bubbles appear one by one, stacked top to bottom.
    messages: [{"who", "text", "side": "left"|"right", "at": seconds, "tag": small label left of the text}].
    Fields: title, title_color, label (pill top-right of the card, e.g. "Example"), msg_size (default 36)."""
    card(ctx, PX, PY, PW, PH, title=s.get("title", "Chat"), tcol=colr(s.get("title_color", "green")))
    if s.get("label"):
        lw_ = tw(ctx, s["label"], BODY, 26, True) + 44
        box(ctx, PX + PW - 40 - lw_, PY + 40, lw_, 46, 23, ORANGE, .15); text(ctx, s["label"], PX + PW - 40 - lw_ / 2, PY + 73, BODY, 26, (.75, .35, .22), True)
    ms = s.get("msg_size", 36); y = PY + 125
    for k, m in enumerate(s.get("messages", [])[:5]):
        right = m.get("side", "left") == "right"; t0 = m.get("at", .2 + k * .6)
        tag = m.get("tag", ""); tagw = tw(ctx, tag, BODY, ms, True) + 18 if tag else 0
        ls_ = wrap(ctx, m.get("text", ""), PW - 300 - tagw, BODY, ms, True)[:3]
        bw = max(tw(ctx, ln, BODY, ms, True) for ln in ls_) + tagw + 60; bh = 36 + ms * 1.25 * len(ls_)
        who_h = 34 if m.get("who") else 0
        q = eout(prog(t, t0, t0 + .3))
        if q > 0:
            ctx.save(); ctx.translate(0, (1 - q) * 40)
            ax = PX + PW - 70 if right else PX + 70
            if m.get("who"): text(ctx, m["who"], ax + (-30 if right else 30), y + 24, BODY, 26, GREY, True, "r" if right else "l", q)
            if not right: avatar(ctx, ax, y + who_h + bh / 2, 32, m.get("who", "AI")[:1].upper() if m.get("who") else "A", GREEN, q)
            bx = PX + PW - 40 - bw if right else PX + 120
            box(ctx, bx, y + who_h, bw, bh, 26, (.86, .97, .88) if right else (.92, .94, .99), q)
            if tag: text(ctx, tag, bx + 30, y + who_h + 18 + ms, BODY, ms, BLUE, True, "l", q)
            for j, ln in enumerate(ls_): text(ctx, ln, bx + 30 + tagw, y + who_h + 18 + ms + ms * 1.25 * j, BODY, ms, INK, True, "l", q)
            ctx.restore()
        y += who_h + bh + 22


def _chat_question(ctx, t, d, T, s):
    """Chat variant (P_chat with a "question" field): one big incoming question bubble and a reply being typed.
    Fields: title, title_color, asker (name), question, q_size (default 72), answerer, reply, reply_size (default 54),
    static (true: everything already in place at t=0, for a composed first frame)."""
    card(ctx, PX, PY, PW, PH, title=s.get("title", "Chat"), tcol=colr(s.get("title_color", "green")))
    st = s.get("static", False)
    q = 1.0 if st else eout(prog(t, .1, .4)); qs = s.get("q_size", 72)
    ql = wrap(ctx, s["question"], PW - 230, BODY, qs, True)[:3]
    ax, ay = PX + 80, PY + 160
    avatar(ctx, ax, ay + 40, 40, (s.get("asker", "HR") or "H")[0].upper(), BLUE, q)
    text(ctx, s.get("asker", "HR"), ax + 60, ay + 30, BODY, 30, GREY, True, "l", q)
    bw = max(tw(ctx, ln, BODY, qs, True) for ln in ql) + 80; bh = 50 + qs * 1.15 * len(ql)
    bx, by = ax + 50, ay + 55
    box(ctx, bx, by, bw, bh, 30, (.92, .94, .99), q)
    for j, ln in enumerate(ql): text(ctx, ln, bx + 40, by + 25 + qs * .95 + qs * 1.15 * j, BODY, qs, INK, True, "l", q)
    r = 1.0 if st else eout(prog(t, .6, .9)); rs = s.get("reply_size", 54)
    if s.get("reply") and r > 0:
        rw = tw(ctx, s["reply"], BODY, rs, True) + 150; rh = rs * 1.15 + 60
        rx = PX + PW - 40 - rw; ry = by + bh + 70
        text(ctx, s.get("answerer", "Tum"), PX + PW - 50, ry - 18, BODY, 30, GREY, True, "r", r)
        box(ctx, rx, ry, rw, rh, 30, (.86, .97, .88), r)
        text(ctx, s["reply"], rx + 40, ry + 30 + rs * .9, BODY, rs, INK, True, "l", r)
        for k in range(3):  # typing dots after the reply
            a = .35 + .65 * (.5 + .5 * math.sin(T * 8 - k * .9))
            ctx.new_path(); ctx.arc(rx + rw - 90 + k * 26, ry + rh / 2 + 4, 8, 0, 2 * math.pi); fill(ctx, GREEN, r * a)


def P_subscribe(ctx, t, d, T, s):
    """Short ending: a "link" row and a "subscribe" row whose button gets tapped (Subscribe -> Subscribed), with the
    stamp sitting on the subscribe row. Fields: title, title_color, link [title, sub], sub [title, sub], button, done,
    row2_at, tap_at, stamp_at (fractions of the scene), stamp, stamp_color."""
    card(ctx, PX, PY, PW, PH, title=s.get("title"), tcol=colr(s.get("title_color", "ink")))
    rx, rw, rh = PX + 40, PW - 80, 230
    lt, ls = (s.get("link", ["Link", "Description mein"]) + [""])[:2]
    y1 = PY + 130; q = eout(prog(t, .1, .45))
    if q > 0:
        ctx.save(); ctx.translate((1 - q) * 160, 0)
        box(ctx, rx, y1, rw, rh, 28, (.93, .95, 1.0), q)
        ix, iy = rx + 95, y1 + rh / 2  # chain-link icon
        ctx.set_line_width(12); ctx.set_source_rgba(*BLUE, q)
        for dx_ in (-20, 20):
            ctx.save(); ctx.translate(ix + dx_, iy + (12 if dx_ > 0 else -12)); ctx.rotate(-.78)
            ctx.new_path(); rrect(ctx, -38, -20, 76, 40, 20); ctx.stroke(); ctx.restore()
        text(ctx, lt, rx + 190, y1 + 100, BODY, 60, INK, True, "l", q); text(ctx, ls, rx + 190, y1 + 162, BODY, 38, BLUE, True, "l", q)
        ay = y1 + rh / 2 + 10 * math.sin(T * 7); ax = rx + rw - 80  # bouncing down arrow
        ctx.set_source_rgba(*BLUE, q); ctx.set_line_width(12); ctx.set_line_cap(cairo.LINE_CAP_ROUND)
        ctx.new_path(); ctx.move_to(ax, ay - 50); ctx.line_to(ax, ay + 40); ctx.move_to(ax - 32, ay + 10); ctx.line_to(ax, ay + 42); ctx.line_to(ax + 32, ay + 10); ctx.stroke()
        ctx.restore()
    st, ss = (s.get("sub", ["Subscribe", ""]) + [""])[:2]
    y2 = y1 + rh + 40; t2 = d * s.get("row2_at", .3); q = eout(prog(t, t2, t2 + .35))
    tap = d * s.get("tap_at", .6); done = t >= tap
    if q > 0:
        ctx.save(); ctx.translate((1 - q) * 160, 0)
        box(ctx, rx, y2, rw, rh, 28, (1.0, .94, .93), q)
        ctx.new_path(); ctx.arc(rx + 95, y2 + rh / 2, 58, 0, 2 * math.pi); fill(ctx, RED, q)  # bell avatar
        bx_, by_ = rx + 95, y2 + rh / 2; ctx.set_source_rgba(*WHITE, q)
        ctx.new_path(); ctx.move_to(bx_ - 26, by_ + 16); ctx.curve_to(bx_ - 22, by_ - 34, bx_ + 22, by_ - 34, bx_ + 26, by_ + 16); ctx.close_path(); ctx.fill()
        ctx.new_path(); ctx.arc(bx_, by_ + 24, 8, 0, 2 * math.pi); ctx.fill()
        text(ctx, st, rx + 190, y2 + 92, BODY, 60, INK, True, "l", q); text(ctx, ss, rx + 190, y2 + 146, BODY, 30, GREY, True, "l", q)
        lab = s.get("done", "Subscribed") if done else s.get("button", "Subscribe")
        bw = max(tw(ctx, s.get("done", "Subscribed"), BODY, 28, True), tw(ctx, s.get("button", "Subscribe"), BODY, 28, True)) + 50
        bxx, byy = rx + rw - 30 - bw, y2 + rh / 2 - 30
        pr = clamp(1 - abs(t - tap) / .2)
        ctx.save(); ctx.translate(bxx + bw / 2, byy + 30); ctx.scale(1 - .08 * pr, 1 - .08 * pr); ctx.translate(-(bxx + bw / 2), -(byy + 30))
        box(ctx, bxx, byy, bw, 60, 30, (.86, .86, .88) if done else RED, q)
        text(ctx, lab, bxx + bw / 2, byy + 40, BODY, 28, INK if done else WHITE, True, alpha=q); ctx.restore()
        if 0 <= t - tap < .5:
            rg = prog(t, tap, tap + .5)
            ctx.new_path(); ctx.arc(bxx + bw / 2, byy + 30, 30 + 60 * rg, 0, 2 * math.pi); ctx.set_source_rgba(*RED, .6 * (1 - rg)); ctx.set_line_width(8); ctx.stroke()
        ctx.restore()
    if s.get("stamp"):
        stamp(ctx, t, d * s.get("stamp_at", .68), rx + rw / 2 - 70, y2 + rh - 12, s["stamp"], colr(s.get("stamp_color", "red")), 84, -.06)


PANELS = {"phone_lock": P_phone_lock, "phone_footage": P_phone_footage, "browser_footage": P_browser_footage,
          "rows": P_rows, "compare": P_compare, "prompt": P_prompt, "map": P_map, "email": P_email, "inbox": P_inbox,
          "roles": P_roles, "grid": P_grid, "code_cost": P_code_cost, "reveal": P_reveal, "cta": P_cta, "chat": P_chat,
          "subscribe": P_subscribe}
UNSCALED = {"phone_lock", "phone_footage", "browser_footage"}


def draw_panel(ctx, kind, t, d, T, s, settled=False):
    ctx.save()
    pin = eout(prog(t, 0, .45)); pout = prog(t, d - .25, d)
    if (kind == "phone_lock" and s.get("no_slide_in")) or settled: pin = 1
    if s.get("no_slide_out"): pout = 0  # optional: panel stays to the last frame (end beats)
    ctx.translate((1 - pin) * 700 - eout(pout) * 900, 0)
    if kind not in UNSCALED:
        ctx.translate(W / 2, PY + PH / 2); ctx.rotate((1 - pin) * .06); ctx.translate(-W / 2, -(PY + PH / 2))
        _panel_xform(ctx)
    PANELS[kind](ctx, t, d, T, s)
    ctx.restore()
    if kind == "cta":
        P_cta_overlay(ctx, t, d, T, s)
