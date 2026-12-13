"""Render a voiced vertical video (1080x1920, 30 fps) from a plan JSON.

Usage: python3 render.py PLAN.json WORKDIR OUT.mp4 [VARIANT]
VARIANT "youtube" renders the Shorts version, whose last scene comes from
plan["variants"]["youtube"]["last_scene"] (Shorts have no DMs).

The plan (see pipeline/plan_example.json) lists scenes. Each scene has
  text  : what the viewer reads as captions (Hinglish is fine)
  say   : the same words spelled in Devanagari for the voice
  visual: {"type": one of hook|steps|prompt|chat|bignum|compare|browser|cta, ...}
The video's look comes from plan["theme"] and plan["seed"], so two plans with
different themes or seeds look different.
"""
import json
import math
import os
import random
import subprocess
import sys
import zlib

import numpy as np

from PIL import Image, ImageDraw, ImageFilter

sys.path.insert(0, os.path.dirname(__file__))
import music  # noqa: E402
import textkit as tk  # noqa: E402
import tts  # noqa: E402

W, H, FPS = 1080, 1920, 30
SAFE_L, SAFE_R = 70, 1080 - 150      # right side holds the like/comment buttons
TOP, CONTENT_BOTTOM = 230, 1180
CAP_Y = 1250                          # captions sit above the bottom UI area

THEMES = {
    "midnight": dict(bg=[(12, 14, 38), (40, 20, 80)], fg=(255, 255, 255), accent=(255, 200, 60),
                     card=(255, 255, 255, 28), card_fg=(255, 255, 255), deco="dots", family="sans",
                     cap_bg=(255, 200, 60), cap_fg=(20, 20, 30)),
    "paper": dict(bg=[(250, 246, 236), (238, 230, 214)], fg=(30, 30, 40), accent=(220, 70, 50),
                  card=(255, 255, 255, 235), card_fg=(30, 30, 40), deco="lines", family="serif",
                  cap_bg=(30, 30, 40), cap_fg=(255, 255, 255)),
    "neon": dict(bg=[(5, 5, 10), (10, 30, 40)], fg=(235, 255, 250), accent=(0, 240, 200),
                 card=(0, 240, 200, 30), card_fg=(235, 255, 250), deco="grid", family="sans",
                 cap_bg=(0, 0, 0), cap_fg=(0, 240, 200)),
    "sunrise": dict(bg=[(255, 120, 80), (255, 190, 90)], fg=(40, 20, 10), accent=(255, 255, 255),
                    card=(255, 255, 255, 210), card_fg=(40, 20, 10), deco="circles", family="sans",
                    cap_bg=(40, 20, 10), cap_fg=(255, 255, 255)),
    "ocean": dict(bg=[(10, 60, 110), (20, 140, 170)], fg=(255, 255, 255), accent=(255, 230, 120),
                  card=(0, 20, 40, 120), card_fg=(255, 255, 255), deco="waves", family="sans",
                  cap_bg=(255, 255, 255), cap_fg=(10, 40, 80)),
    "mint": dict(bg=[(224, 248, 236), (196, 236, 220)], fg=(15, 50, 40), accent=(10, 130, 90),
                 card=(255, 255, 255, 240), card_fg=(15, 50, 40), deco="stripes", family="sans",
                 cap_bg=(10, 130, 90), cap_fg=(255, 255, 255)),
    "slate": dict(bg=[(32, 36, 44), (52, 58, 70)], fg=(240, 240, 245), accent=(255, 105, 140),
                  card=(255, 255, 255, 22), card_fg=(240, 240, 245), deco="corners", family="serif",
                  cap_bg=(255, 105, 140), cap_fg=(255, 255, 255)),
    "lemon": dict(bg=[(255, 236, 90), (255, 214, 60)], fg=(20, 20, 20), accent=(20, 20, 20),
                  card=(20, 20, 20, 235), card_fg=(255, 236, 90), deco="dots", family="sans",
                  cap_bg=(20, 20, 20), cap_fg=(255, 236, 90)),
}


# ---------------------------------------------------------------- colour
def _lum(c):
    def ch(v):
        v /= 255
        return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4
    return 0.2126 * ch(c[0]) + 0.7152 * ch(c[1]) + 0.0722 * ch(c[2])


def contrast(a, b):
    la, lb = sorted([_lum(a), _lum(b)], reverse=True)
    return (la + 0.05) / (lb + 0.05)


def over(card, base):
    """Colour of a semi-transparent card drawn over the base colour."""
    if len(card) == 4:
        a = card[3] / 255
        return tuple(int(card[i] * a + base[i] * (1 - a)) for i in range(3))
    return card


def readable(color, bg, fallbacks):
    """`color` if it reads on `bg` (contrast >= 3), else the best fallback."""
    if contrast(color, bg) >= 3:
        return color
    return max(fallbacks, key=lambda c: contrast(c, bg))


def on_card_accent(theme):
    card = over(theme["card"], theme["bg"][0])
    return readable(theme["accent"], card, [theme["card_fg"], (0, 0, 0), (255, 255, 255)])


# ---------------------------------------------------------------- background
def background(theme, seed):
    rng = random.Random(seed)
    big = Image.new("RGB", (W, H + 400))
    c1, c2 = theme["bg"]
    t = np.linspace(0, 1, big.height)[:, None]
    grad = (np.array(c1)[None, :] * (1 - t) + np.array(c2)[None, :] * t).astype("uint8")
    big = Image.fromarray(np.repeat(grad[:, None, :], W, axis=1), "RGB")
    d = ImageDraw.Draw(big, "RGBA")
    a = theme["accent"]
    soft = (a[0], a[1], a[2], 26)
    deco = theme["deco"]
    if deco == "dots":
        step = rng.choice([60, 70, 80])
        for y in range(0, big.height, step):
            for x in range((y // step % 2) * step // 2, W, step):
                d.ellipse([x - 4, y - 4, x + 4, y + 4], fill=soft)
    elif deco == "grid":
        step = rng.choice([80, 96, 120])
        for x in range(0, W, step):
            d.line([x, 0, x, big.height], fill=(a[0], a[1], a[2], 30), width=2)
        for y in range(0, big.height, step):
            d.line([0, y, W, y], fill=(a[0], a[1], a[2], 30), width=2)
    elif deco == "lines":
        for y in range(0, big.height, 64):
            d.line([0, y, W, y], fill=(120, 140, 200, 40), width=2)
        d.line([110, 0, 110, big.height], fill=(220, 80, 80, 60), width=3)
    elif deco == "circles":
        for _ in range(7):
            r = rng.randint(120, 380)
            x, y = rng.randint(-100, W + 100), rng.randint(0, big.height)
            d.ellipse([x - r, y - r, x + r, y + r], fill=(255, 255, 255, 30))
    elif deco == "waves":
        for k in range(9):
            pts = [(x, 300 + k * 230 + 40 * math.sin(x / 120 + k)) for x in range(0, W + 20, 20)]
            d.line(pts, fill=(255, 255, 255, 28), width=6)
    elif deco == "stripes":
        for x in range(-big.height, W, 90):
            d.line([x, big.height, x + big.height, 0], fill=(a[0], a[1], a[2], 22), width=26)
    elif deco == "corners":
        for (x, y) in [(60, 180), (W - 60, 180), (60, H - 260), (W - 60, H - 260)]:
            d.rectangle([x - 40, y - 4, x + 40, y + 4], fill=(a[0], a[1], a[2], 120))
    return big


# ---------------------------------------------------------------- cards
def rounded(d, box, r, fill, outline=None, width=0):
    d.rounded_rectangle(box, r, fill=fill, outline=outline, width=width)


def layer():
    return Image.new("RGBA", (W, H), (0, 0, 0, 0))


def title_block(d, theme, text, y, max_h=360, start=104, color=None):
    size, lines = tk.fit(text, SAFE_R - SAFE_L, max_h, start=start, family=theme["family"])
    for i, ln in enumerate(lines):
        tk.draw(d, ((SAFE_L + SAFE_R) / 2, y + i * tk.line_h(size)), ln, size,
                color or theme["fg"], theme["family"], anchor="ma")
    return y + len(lines) * tk.line_h(size)


def kicker(d, theme, text, y):
    if not text:
        return y
    size = 40
    w = tk.text_w(text, size, "sans") + 60
    x0 = (SAFE_L + SAFE_R) / 2 - w / 2
    rounded(d, [x0, y, x0 + w, y + 74], 37, fill=theme["accent"])
    fg = theme["bg"][0] if sum(theme["accent"]) > 380 else (255, 255, 255)
    tk.draw(d, ((SAFE_L + SAFE_R) / 2, y + 6), text, size, fg, "sans", anchor="ma")
    return y + 110


EMOJI_FONT = "/usr/share/fonts/truetype/noto/NotoColorEmoji.ttf"


def emoji_img(ch, size=230):
    from PIL import ImageFont
    try:
        f = ImageFont.truetype(EMOJI_FONT, 109)
    except OSError:
        return None
    im = Image.new("RGBA", (160, 160), (0, 0, 0, 0))
    ImageDraw.Draw(im).text((80, 80), ch, font=f, embedded_color=True, anchor="mm")
    bb = im.getbbox()
    if not bb:
        return None
    im = im.crop(bb)
    r = size / max(im.size)
    return im.resize((int(im.width * r), int(im.height * r)), Image.LANCZOS)


def with_icon(states, icon):
    """Put an emoji icon above the scene's content."""
    em = emoji_img(icon) if icon else None
    if em is None:
        return states
    bb = states[-1].getbbox() or (0, TOP, W, TOP)
    out = []
    for st in states:
        L = layer()
        L.alpha_composite(st, (0, em.height + 40))
        L.alpha_composite(em, (int((SAFE_L + SAFE_R) / 2 - em.width / 2), max(TOP - 60, bb[1] - 10)))
        out.append(L)
    return out


EVEN_TIMED = {"prompt"}  # these reveal over time, not one state per sentence


def states_for(scene, theme):
    st = _states_for(scene, theme)
    return with_icon(st, scene["visual"].get("icon"))


def hexcol(c, default):
    if isinstance(c, str) and c.startswith("#") and len(c) == 7:
        return tuple(int(c[i:i + 2], 16) for i in (1, 3, 5))
    return default


def draw_poster(base, box, spec, value=None, ring=False, seed=1):
    """A sample offer poster (made-up shop, clearly marked as a sample)."""
    rng = random.Random(seed)
    x0, y0, x1, y1 = [int(v) for v in box]
    pw, ph = x1 - x0, y1 - y0
    bgc = hexcol(spec.get("bg"), (200, 30, 40))
    fgc = hexcol(spec.get("fg"), (255, 255, 255))
    acc = hexcol(spec.get("accent"), (255, 200, 60))
    P = Image.new("RGBA", (pw, ph), (0, 0, 0, 0))
    d = ImageDraw.Draw(P, "RGBA")
    d.rounded_rectangle([0, 0, pw - 1, ph - 1], 36, fill=(*bgc, 255))
    # translucent shapes go on their own layer and are blended in (drawing
    # them straight onto P would replace its alpha and make holes)
    O = Image.new("RGBA", (pw, ph), (0, 0, 0, 0))
    od = ImageDraw.Draw(O)
    for _ in range(28):  # confetti
        r = rng.randint(6, 16)
        cx, cy = rng.randint(0, pw), rng.randint(0, ph)
        od.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(*acc, rng.randint(90, 200)))
    od.polygon([(0, int(ph * 0.62)), (pw, int(ph * 0.5)), (pw, ph), (0, ph)], fill=(0, 0, 0, 40))
    mask = Image.new("L", (pw, ph), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, pw - 1, ph - 1], 36, fill=255)
    O.putalpha(Image.fromarray(np.minimum(np.array(O.getchannel("A")), np.array(mask))))
    P.alpha_composite(O)
    d = ImageDraw.Draw(P, "RGBA")
    cx = pw / 2
    band_top = int(ph * 0.83) if spec.get("date") else ph
    # measure the text blocks, then centre them between the top and the date band
    blocks = []
    if spec.get("shop"):
        sz, ls = tk.fit(spec["shop"], pw - 80, int(ph * 0.16), start=int(pw * 0.09), minimum=26)
        blocks.append(("shop", sz, ls, 0))
    if spec.get("kicker"):
        sz, ls = tk.fit(spec["kicker"], pw - 120, int(ph * 0.1), start=int(pw * 0.07), minimum=24)
        blocks.append(("kicker", sz, ls[:1], 30))
    big = value or spec.get("big", "20% OFF")
    sz, ls = tk.fit(big, pw - 60, int(ph * 0.3), start=int(pw * 0.24), minimum=40)
    blocks.append(("big", sz, ls, 20))
    if spec.get("line"):
        sz, ls = tk.fit(spec["line"], pw - 80, int(ph * 0.16), start=int(pw * 0.07), minimum=24)
        blocks.append(("line", sz, ls, 16))
    if spec.get("footer"):
        sz, ls = tk.fit(spec["footer"], pw - 60, int(ph * 0.07), start=max(26, int(pw * 0.06)), minimum=16,
                        family="sans_reg")
        blocks.append(("footer", sz, ls, 24))
    total = sum(len(ls) * tk.line_h(sz) + gap for _, sz, ls, gap in blocks)
    top_free = int(ph * 0.1)  # room for the SAMPLE tag
    y = top_free + max(0, (band_top - top_free - total) // 2)
    for kind, sz, ls, gap in blocks:
        y += gap
        if kind == "kicker":
            tw = tk.text_w(ls[0], sz) + 50
            d.rounded_rectangle([cx - tw / 2, y, cx + tw / 2, y + tk.line_h(sz)], 20, fill=(*acc, 255))
            tk.draw(d, (cx, y), ls[0], sz, bgc, "sans", anchor="ma")
            y += tk.line_h(sz)
            continue
        by = y
        col = acc if kind == "big" else fgc
        for ln in ls:
            if kind == "big":
                tk.draw(d, (cx, y), ln, sz, col, "sans", anchor="ma", stroke=3, stroke_fill=(0, 0, 0, 90))
            else:
                tk.draw(d, (cx, y), ln, sz, col, "sans" if kind != "footer" else "sans_reg", anchor="ma")
            y += tk.line_h(sz)
        if kind == "big" and ring:
            d.rounded_rectangle([30, by - 6, pw - 30, y + 6], 30, outline=(255, 255, 255, 255), width=8)
    if spec.get("date"):
        sz = max(34, int(pw * 0.065))
        d.rectangle([0, band_top, pw, band_top + int(tk.line_h(sz) * 1.15)], fill=(*acc, 255))
        tk.draw(d, (cx, band_top + 4), spec["date"], sz, bgc, "sans", anchor="ma")
    # clear "sample" tag in the top-right corner
    tag = "SAMPLE · उदाहरण"
    ts = 36
    tw = tk.text_w(tag, ts) + 40
    d.rounded_rectangle([pw - tw - 18, 18, pw - 18, 18 + tk.line_h(ts) + 6], 24, fill=(255, 255, 255, 255))
    tk.draw(d, (pw - tw - 18 + 20, 20), tag, ts, (30, 30, 30), "sans")
    base.alpha_composite(P, (x0, y0))


def phone_frame(L, box, label="Status"):
    d = ImageDraw.Draw(L, "RGBA")
    x0, y0, x1, y1 = box
    d.rounded_rectangle([x0 - 24, y0 - 90, x1 + 24, y1 + 40], 60, fill=(20, 20, 24, 255))
    d.rounded_rectangle([x0, y0 - 66, x1, y1 + 16], 44, fill=(10, 10, 12, 255))
    for i in range(4):  # story progress segments
        sx = x0 + 20 + i * ((x1 - x0 - 40) / 4)
        d.rounded_rectangle([sx, y0 - 50, sx + (x1 - x0 - 40) / 4 - 10, y0 - 42], 4,
                            fill=(255, 255, 255, 230 if i == 0 else 90))
    d.ellipse([x0 + 20, y0 - 36, x0 + 52, y0 - 4], fill=(120, 200, 120, 255))
    tk.draw(d, (x0 + 64, y0 - 42), label, 28, (255, 255, 255), "sans")


def _states_for(scene, theme):
    """Return a list of RGBA layers. Layer k is shown from reveal point k."""
    v = scene["visual"]
    t = v["type"]
    out = []
    if t == "hook":
        L = layer(); d = ImageDraw.Draw(L, "RGBA")
        y = kicker(d, theme, v.get("kicker", ""), TOP + 80)
        y = title_block(d, theme, v["title"], y + 20, max_h=620, start=150)
        if v.get("sub"):
            title_block(d, theme, v["sub"], y + 30, max_h=220, start=68, color=theme["accent"])
        out.append(L)
    elif t == "bignum":
        L = layer(); d = ImageDraw.Draw(L, "RGBA")
        y = kicker(d, theme, v.get("kicker", ""), TOP + 60)
        size, _ = tk.fit(v["number"], SAFE_R - SAFE_L, 360, start=300, family="sans")
        tk.draw(d, ((SAFE_L + SAFE_R) / 2, y), v["number"], size, theme["accent"], "sans", anchor="ma")
        title_block(d, theme, v.get("label", ""), y + tk.line_h(size), max_h=300, start=70)
        out.append(L)
    elif t in ("steps", "checklist"):
        items = v["items"]
        for k in range(1, len(items) + 1):
            L = layer(); d = ImageDraw.Draw(L, "RGBA")
            y = title_block(d, theme, v.get("title", ""), TOP + 20, max_h=220, start=76) + 30
            avail = CONTENT_BOTTOM - y
            row_h = min(240, avail // max(1, len(items)))
            for i, it in enumerate(items[:k]):
                yy = y + i * row_h
                rounded(d, [SAFE_L, yy, SAFE_R, yy + row_h - 22], 26, fill=theme["card"])
                cx, cy = SAFE_L + 62, yy + (row_h - 22) / 2
                bcol = on_card_accent(theme)
                d.ellipse([cx - 38, cy - 38, cx + 38, cy + 38], fill=bcol)
                bf = readable((255, 255, 255), bcol, [(0, 0, 0), theme["card_fg"]])
                if t == "steps":
                    tk.draw(d, (cx, cy - 36), str(i + 1), 50, bf, "sans", anchor="ma")
                else:  # tick drawn as a shape so no font glyph is needed
                    d.line([(cx - 18, cy + 2), (cx - 5, cy + 16), (cx + 20, cy - 14)], fill=bf, width=9, joint="curve")
                size, lines = tk.fit(it, SAFE_R - SAFE_L - 150, row_h - 50, start=66, minimum=34)
                ty = cy - len(lines) * tk.line_h(size) / 2
                for j, ln in enumerate(lines):
                    tk.draw(d, (SAFE_L + 125, ty + j * tk.line_h(size)), ln, size, theme["card_fg"])
            out.append(L)
    elif t == "prompt":
        words = v["text"].split(" ")
        steps = min(10, max(3, len(words) // 3))
        cuts = [max(1, round(len(words) * (i + 1) / steps)) for i in range(steps)]
        chips = v.get("chips", [])
        frames = [(" ".join(words[:c]), 0) for c in cuts] + [(v["text"], k + 1) for k in range(len(chips))]
        for partial, nchips in frames:
            L = layer(); d = ImageDraw.Draw(L, "RGBA")
            y = title_block(d, theme, v.get("title", "ये prompt copy करो"), TOP + 20, max_h=200, start=72) + 30
            size, lines = tk.fit(v["text"], SAFE_R - SAFE_L - 80, 520, start=60, minimum=34, family="sans_reg")
            box = [SAFE_L, y, SAFE_R, y + 80 + len(lines) * tk.line_h(size) + 30]
            rounded(d, box, 34, fill=theme["card"], outline=on_card_accent(theme), width=5)
            # reveal words inside the FINAL line layout, so words never jump
            # between lines (a re-wrap overlaps itself during crossfades)
            left = len(partial.split(" "))
            plines = []
            for full_ln in lines:
                wds = full_ln.split(" ")
                if left <= 0:
                    break
                plines.append(" ".join(wds[:left]))
                left -= len(wds)
            plines = plines or [""]
            for j, ln in enumerate(plines):
                tk.draw(d, (box[0] + 40, box[1] + 40 + j * tk.line_h(size)), ln, size, theme["card_fg"], "sans_reg")
            if partial != v["text"]:  # typing cursor
                lx = box[0] + 40 + tk.text_w(plines[-1], size, "sans_reg") + 6
                ly = box[1] + 40 + (len(plines) - 1) * tk.line_h(size)
                d.rectangle([lx, ly + 8, lx + 6, ly + tk.line_h(size) - 8], fill=on_card_accent(theme))
            # chips: one row if they fit at >= 34 px, else a 2-column grid
            cs = 50
            while cs > 34 and sum(tk.text_w(c, cs) + 50 for c in chips) + 20 * (len(chips) - 1) > SAFE_R - SAFE_L:
                cs -= 2
            one_row = sum(tk.text_w(c, cs) + 50 for c in chips) + 20 * (len(chips) - 1) <= SAFE_R - SAFE_L
            cf = readable((255, 255, 255), theme["accent"], [(0, 0, 0), theme["bg"][0]])
            ch_h = tk.line_h(cs) + 16
            if one_row:
                row_w = sum(tk.text_w(c, cs) + 50 for c in chips) + 20 * (len(chips) - 1)
                cx = (SAFE_L + SAFE_R) / 2 - row_w / 2
            for i, chip in enumerate(chips[:nchips]):
                cw = tk.text_w(chip, cs) + 50
                if one_row:
                    x0c, y0c = cx, box[3] + 40
                    cx += cw + 20
                else:
                    colw = (SAFE_R - SAFE_L - 20) / 2
                    x0c = SAFE_L + (i % 2) * (colw + 20) + (colw - cw) / 2
                    y0c = box[3] + 40 + (i // 2) * (ch_h + 20)
                rounded(d, [x0c, y0c, x0c + cw, y0c + ch_h], ch_h // 2, fill=theme["accent"])
                tk.draw(d, (x0c + 25, y0c + 4), chip, cs, cf, "sans")
            out.append(L)
    elif t == "chat":
        msgs = v["messages"]  # [{"from": "you"|"ai", "text": ...}]
        for k in range(1, len(msgs) + 1):
            L = layer(); d = ImageDraw.Draw(L, "RGBA")
            y = title_block(d, theme, v.get("title", ""), TOP + 10, max_h=180, start=70) + 30
            for m in msgs[:k]:
                you = m["from"] == "you"
                maxw = int((SAFE_R - SAFE_L) * 0.82)
                size, lines = tk.fit(m["text"], maxw - 70, 380, start=50, minimum=32)
                bw = max(tk.text_w(l, size) for l in lines) + 70
                bh = len(lines) * tk.line_h(size) + 50
                x0 = SAFE_R - bw if you else SAFE_L
                fill = theme["accent"] if you else theme["card"]
                fg = (theme["bg"][0] if sum(theme["accent"]) > 380 else (255, 255, 255)) if you else theme["card_fg"]
                rounded(d, [x0, y, x0 + bw, y + bh], 30, fill=fill)
                for j, ln in enumerate(lines):
                    tk.draw(d, (x0 + 35, y + 22 + j * tk.line_h(size)), ln, size, fg)
                y += bh + 30
            out.append(L)
    elif t == "compare":
        L = layer(); d = ImageDraw.Draw(L, "RGBA")
        y = title_block(d, theme, v.get("title", ""), TOP + 20, max_h=200, start=72) + 30
        mid = (SAFE_L + SAFE_R) // 2
        cols = [(v["left_head"], v["left"], SAFE_L, mid - 15), (v["right_head"], v["right"], mid + 15, SAFE_R)]
        fitted = [tk.fit(body, x1 - x0 - 50, CONTENT_BOTTOM - y - 220, start=60, minimum=30)
                  for (_, body, x0, x1) in cols]
        size = min(f[0] for f in fitted)
        fitted = [tk.wrap(body, size, x1 - x0 - 50) for (_, body, x0, x1) in cols]
        bottom = min(CONTENT_BOTTOM - 40, y + 130 + max(len(l) for l in fitted) * tk.line_h(size) + 40)
        badge = v.get("badge")
        base_layer = L
        for col, ((head, body, x0, x1), lines) in enumerate(zip(cols, fitted)):
            rounded(d, [x0, y, x1, bottom], 28, fill=theme["card"] if col == 0 else (*theme["accent"], 60))
            hc = on_card_accent(theme) if col == 0 else readable(
                theme["fg"], over((*theme["accent"], 60), theme["bg"][0]), [theme["card_fg"], (0, 0, 0), (255, 255, 255)])
            hs, _ = tk.fit(head, x1 - x0 - 30, 80, start=56, minimum=34)
            tk.draw(d, ((x0 + x1) / 2, y + 30), head, hs, hc, anchor="ma")
            fg = theme["card_fg"] if col == 0 else readable(
                theme["fg"], over((*theme["accent"], 60), theme["bg"][0]), [theme["card_fg"], (0, 0, 0), (255, 255, 255)])
            for j, ln in enumerate(lines):
                tk.draw(d, (x0 + 25, y + 130 + j * tk.line_h(size)), ln, size, fg)
            out.append(L.copy())  # left card first, then both
        if badge:
            bs, _ = tk.fit(badge, SAFE_R - SAFE_L - 100, 90, start=50, minimum=30)
            bw = tk.text_w(badge, bs) + 60
            bx = (SAFE_L + SAFE_R) / 2 - bw / 2
            rounded(d, [bx, bottom + 30, bx + bw, bottom + 50 + tk.line_h(bs)], 30, fill=theme["accent"])
            bf = readable((255, 255, 255), theme["accent"], [(0, 0, 0), theme["bg"][0]])
            tk.draw(d, ((SAFE_L + SAFE_R) / 2, bottom + 38), badge, bs, bf, "sans", anchor="ma")
            out.append(L.copy())
    elif t == "browser":
        body = []
        for line in v.get("lines", []):
            size, ls = tk.fit(line, SAFE_R - SAFE_L - 80, 260, start=62, minimum=34)
            body.append((size, ls))
        L0 = layer()
        y = title_block(ImageDraw.Draw(L0, "RGBA"), theme, v.get("title", ""), TOP + 20, max_h=200, start=72) + 30
        h_body = sum(len(ls) * tk.line_h(sz) + 24 for sz, ls in body)
        for upto in range(1, max(1, len(body)) + 1):
          L = layer(); d = ImageDraw.Draw(L, "RGBA")
          title_block(d, theme, v.get("title", ""), TOP + 20, max_h=200, start=72)
          box = [SAFE_L, y, SAFE_R, min(CONTENT_BOTTOM - 40, y + 150 + h_body + 30)]
          rounded(d, box, 28, fill=(255, 255, 255, 245))
          rounded(d, [box[0], box[1], box[2], box[1] + 100], 28, fill=(230, 232, 238, 255))
          for i, c in enumerate([(240, 90, 90), (245, 190, 70), (90, 200, 110)]):
              d.ellipse([box[0] + 30 + i * 46, box[1] + 36, box[0] + 60 + i * 46, box[1] + 66], fill=c)
          rounded(d, [box[0] + 180, box[1] + 22, box[2] - 30, box[1] + 80], 29, fill=(255, 255, 255, 255))
          us, _ = tk.fit(v["url"], box[2] - box[0] - 260, 50, start=36, minimum=24, family="sans_reg")
          tk.draw(d, (box[0] + 210, box[1] + 26), v["url"], us, (60, 60, 70), "sans_reg")
          yy = box[1] + 150
          for size, ls in body[:upto]:
              for ln in ls:
                  tk.draw(d, (box[0] + 40, yy), ln, size, (30, 30, 40))
                  yy += tk.line_h(size)
              yy += 24
          out.append(L)
    elif t == "poster":
        # sample result poster; optional headline above, optional edit (value change), optional phone frame
        seed = zlib.crc32(json.dumps(v.get("poster", {}), sort_keys=True).encode()) % 10000
        values = [v["poster"].get("big", "20% OFF")] + ([v["edit_to"]] if v.get("edit_to") else [])
        for k, val in enumerate(values):
            L = layer(); d = ImageDraw.Draw(L, "RGBA")
            y = TOP + 10
            if v.get("headline"):
                y = title_block(d, theme, v["headline"], y, max_h=280, start=104) + 20
            if v.get("frame") == "phone":
                pw = 520; ph = int(pw * 16 / 9)
                ph = min(ph, CONTENT_BOTTOM - y - 140); pw = int(ph * 9 / 16)
                box = [W / 2 - pw / 2 - 40, y + 90, W / 2 + pw / 2 - 40, y + 90 + ph]
                phone_frame(L, box, v.get("frame_label", "Status"))
            else:
                ph = min(CONTENT_BOTTOM - y - 20, 820); pw = min(int(ph * 4 / 5), SAFE_R - SAFE_L)
                box = [(SAFE_L + SAFE_R) / 2 - pw / 2, y, (SAFE_L + SAFE_R) / 2 + pw / 2, y + ph]
            draw_poster(L, box, v["poster"], value=val, ring=(k > 0), seed=seed)
            out.append(L)
    elif t == "cta" and not v.get("keyword"):
        # platform ending without a DM keyword (YouTube Shorts: subscribe + link in description)
        L = layer(); d = ImageDraw.Draw(L, "RGBA")
        y = title_block(d, theme, v.get("title", "ऐसी AI tricks रोज़"), TOP + 60, max_h=300, start=100) + 40
        box_text = v.get("box", "SUBSCRIBE")
        bs, _ = tk.fit(box_text, SAFE_R - SAFE_L - 140, 160, start=110, minimum=50)
        bw = tk.text_w(box_text, bs) + 120
        x0 = (SAFE_L + SAFE_R) / 2 - bw / 2
        rounded(d, [x0, y + 20, x0 + bw, y + 40 + tk.line_h(bs)], 40, fill=(230, 30, 40))
        tk.draw(d, ((SAFE_L + SAFE_R) / 2, y + 30), box_text, bs, (255, 255, 255), "sans", anchor="ma")
        if v.get("sub"):
            title_block(d, theme, v["sub"], y + 100 + tk.line_h(bs), max_h=260, start=60)
        out.append(L)
    elif t == "cta":
        L = layer(); d = ImageDraw.Draw(L, "RGBA")
        y = title_block(d, theme, v.get("title", "Link चाहिए?"), TOP + 60, max_h=260, start=100) + 40
        kw = v["keyword"]
        line1 = v.get("line", "DM में ये word भेजो")
        y = title_block(d, theme, line1, y, max_h=150, start=58)
        bw = tk.text_w(kw, 130) + 120
        x0 = (SAFE_L + SAFE_R) / 2 - bw / 2
        rounded(d, [x0, y + 30, x0 + bw, y + 230], 40, fill=theme["accent"])
        fg = theme["bg"][0] if sum(theme["accent"]) > 380 else (255, 255, 255)
        tk.draw(d, ((SAFE_L + SAFE_R) / 2, y + 40), kw, 130, fg, "sans", anchor="ma")
        if v.get("sub"):
            title_block(d, theme, v["sub"], y + 290, max_h=220, start=56)
        out.append(L)
    else:
        raise ValueError(f"unknown visual type {t}")
    return out


def reveal_times(n_states, sentences, dur):
    """Times (s, scene-relative) at which each state appears."""
    if n_states <= 1:
        return [0.0]
    if len(sentences) >= n_states:
        # one item per sentence; extra sentences at the start are an intro,
        # so the first item is on screen from the scene start anyway
        tail = sentences[len(sentences) - n_states:]
        return [0.0] + [s[1] for s in tail[1:]]
    return [i * dur / n_states for i in range(n_states)]


# ---------------------------------------------------------------- captions
def chunk_words(text, max_chars=24, max_words=5):
    words, chunks, cur = text.split(), [], []
    postpos = {"के", "की", "का", "को", "में", "पर", "से", "लिए", "लिए।"}
    helpers = {"है", "हैं", "है।", "हैं।", "है,", "था", "थे", "थी", "हो", "हो।", "दो।", "लो।", "दो", "लो", "करो।", "जाओ।"}
    for w in words:
        if cur and w.strip("।,?!") not in {h.strip("।,?!") for h in helpers} and (
                len(" ".join(cur + [w])) > max_chars or len(cur) >= max_words):
            chunks.append(" ".join(cur)); cur = []
        cur.append(w)
    if cur:
        chunks.append(" ".join(cur))
    # don't leave a 1-2 word tail flashing on its own: merge or rebalance it
    # a chunk shouldn't end on a postposition-leading word like "के" (keep "के लिए" together)
    for i in range(len(chunks) - 1):
        ws = chunks[i].split()
        nxt = chunks[i + 1].split()
        if len(ws) > 1 and ws[-1] in postpos and nxt and nxt[0].strip("।,?!") in postpos:
            chunks[i] = " ".join(ws[:-1]); chunks[i + 1] = " ".join([ws[-1]] + nxt)
    if len(chunks) >= 2 and len(chunks[-1].split()) <= 2:
        merged = chunks[-2] + " " + chunks[-1]
        if len(merged) <= max_chars + 10:
            chunks[-2:] = [merged]
        else:
            ws = merged.split()
            h = (len(ws) + 1) // 2
            while 1 < h < len(ws) - 1 and ws[h].strip("।,?!") in postpos:
                h -= 1
            chunks[-2:] = [" ".join(ws[:h]), " ".join(ws[h:])]
    return chunks


def caption_track(scene_text, sentences, dur):
    """[(start, end, chunk)] for one scene, timed by character share inside
    each spoken sentence."""
    shown = tts.split_sentences(scene_text)
    if len(shown) == len(sentences):
        pairs = [(s, a, b) for s, (_, a, b) in zip(shown, sentences)]
    else:
        pairs = [(scene_text, 0.0, sentences[-1][2] if sentences else dur)]
    track = []
    for txt, a, b in pairs:
        chunks = chunk_words(txt)
        total = sum(len(c) for c in chunks) or 1
        t = a
        for c in chunks:
            d = (b - a) * len(c) / total
            track.append((t, t + d, c))
            t += d
    return track


def caption_img(theme, text, active=-1):
    """Caption box; word number `active` is drawn in the highlight colour."""
    size = 70
    words = text.split()
    lines = tk.wrap(text, size, SAFE_R - SAFE_L - 60)
    # tk.wrap already balances two-line captions
    w = max(tk.text_w(l, size) for l in lines) + 60
    h = len(lines) * tk.line_h(size) + 30
    im = Image.new("RGBA", (int(w) + 20, int(h) + 20), (0, 0, 0, 0))
    d = ImageDraw.Draw(im, "RGBA")
    rounded(d, [10, 10, 10 + w, 10 + h], 22, fill=(*theme["cap_bg"], 235))
    hi = theme.get("cap_hi")
    if not hi:
        cands = [(255, 225, 77), (0, 230, 200), (255, 90, 120), (20, 20, 20), theme["accent"]]
        hi = next((c for c in cands if contrast(c, theme["cap_bg"]) >= 3 and c != theme["cap_fg"]),
                  theme["cap_fg"])
    wi = 0
    for j, ln in enumerate(lines):
        x = 10 + w / 2 - tk.text_w(ln, size) / 2
        for k, word in enumerate(ln.split(" ")):
            piece = word + (" " if k < len(ln.split(" ")) - 1 else "")
            col = hi if wi == active else theme["cap_fg"]
            tk.draw(d, (x, 18 + j * tk.line_h(size)), word, size, col, "sans")
            x += tk.text_w(piece, size)
            wi += 1
    return im


# ---------------------------------------------------------------- main
def ease(x):
    x = max(0.0, min(1.0, x))
    return 1 - (1 - x) ** 3


def render(plan_path, workdir, out_mp4, variant=None):
    plan = json.load(open(plan_path, encoding="utf-8"))
    os.makedirs(workdir, exist_ok=True)
    if variant:
        # e.g. "youtube": swap the last scene for plan["variants"]["youtube"]["last_scene"]
        last = plan.get("variants", {}).get(variant, {}).get("last_scene")
        if not last:
            raise SystemExit(f"plan has no variants.{variant}.last_scene")
        plan["scenes"] = plan["scenes"][:-1] + [last]
        plan_path = os.path.join(workdir, f"plan_{variant}.json")
        json.dump(plan, open(plan_path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    seed = int(plan.get("seed", 1))
    theme = THEMES[plan.get("theme", "midnight")]
    voice = tts.run(plan_path, workdir)

    PAD = 0.3
    scenes = []
    t = 0.0
    for sc, vo in zip(plan["scenes"], voice):
        dur = vo["duration"] + PAD
        states = states_for(sc, theme)
        if sc["visual"]["type"] in EVEN_TIMED:
            n_type = len(states) - len(sc["visual"].get("chips", []))
            typing_end = vo["duration"] * (0.55 if sc["visual"].get("chips") else 0.75)
            rts = [i * typing_end / max(1, n_type) for i in range(n_type)]
            nchips = len(states) - n_type
            rts += [typing_end + (i + 0.15) * (vo["duration"] - typing_end) / max(1, nchips) for i in range(nchips)]
        else:
            rts = reveal_times(len(states), vo["sentences"], vo["duration"])
        caps = [(t + a, t + b, c) for a, b, c in caption_track(sc["text"], vo["sentences"], vo["duration"])]
        scenes.append(dict(start=t, dur=dur, states=states, rts=rts, caps=caps, wav=vo["wav"]))
        t += dur
    total = t

    bg = background(theme, seed).convert("RGBA")
    # centre each scene's content block in the content area (same shift for all its states)
    for sc in scenes:
        bb = sc["states"][-1].getbbox()
        if bb:
            dy = int((TOP + CONTENT_BOTTOM) / 2 - (bb[1] + bb[3]) / 2)
            dy = max(TOP - bb[1], min(dy, CONTENT_BOTTOM - bb[3]))
            if dy:
                moved = []
                for st_ in sc["states"]:
                    m_ = layer(); m_.alpha_composite(st_, (0, dy)); moved.append(m_)
                sc["states"] = moved
    glow = Image.new("RGBA", (700, 700), (0, 0, 0, 0))
    ImageDraw.Draw(glow).ellipse([100, 100, 600, 600], fill=(*theme["accent"], 70 if _lum(theme["bg"][0]) < 0.4 else 30))
    glow = glow.filter(ImageFilter.GaussianBlur(90))
    gp = random.Random(seed).random() * 6.28
    cap_cache = {}
    vid_tmp = os.path.join(workdir, "video_only.mp4")
    ff = subprocess.Popen(
        ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
         "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
         "-pix_fmt", "yuv420p", vid_tmp], stdin=subprocess.PIPE)
    n_frames = int(math.ceil(total * FPS))
    drift = 300 + (seed % 100)  # slow background movement, in pixels over the video
    si = 0
    for fi in range(n_frames):
        ft = fi / FPS
        while si < len(scenes) - 1 and ft >= scenes[si + 1]["start"]:
            si += 1
        sc = scenes[si]
        rel = ft - sc["start"]
        off = int(drift * ft / total) % 400
        frame = bg.crop((0, off, W, off + H))
        gx = int(W / 2 - 350 + 330 * math.sin(gp + ft * 0.6))
        gy = int(700 - 350 + 420 * math.cos(gp + ft * 0.45))
        frame.paste(glow, (gx, gy), glow)
        k = max(i for i, r in enumerate(sc["rts"]) if r <= rel + 1e-6) if sc["rts"] else 0
        st = sc["states"][k]
        # entrance: whole scene slides up on scene start, new items fade in
        e = ease(rel / 0.35)
        if k == 0:
            dy = int((1 - e) * 80)
            lay = st
            if e < 1:
                lay = st.copy(); lay.putalpha(st.getchannel("A").point(lambda a: int(a * e)))
            frame.alpha_composite(lay, (0, dy))
        else:
            e2 = ease((rel - sc["rts"][k]) / 0.3)
            prev = sc["states"][k - 1]
            frame.alpha_composite(prev)
            if e2 < 1:
                lay = st.copy(); lay.putalpha(st.getchannel("A").point(lambda a: int(a * e2)))
                frame.alpha_composite(lay)
            else:
                frame.alpha_composite(st)
        # caption
        hit = next(((a, b, c) for (a, b, c) in sc["caps"] if a <= ft < b), None)
        if hit:
            start, end, cap = hit
            ws = cap.split()
            lens = [len(x) + 1 for x in ws]
            pos = (ft - start) / max(1e-3, end - start) * sum(lens)
            act, acc = 0, 0
            for i, ln_ in enumerate(lens):
                acc += ln_
                if pos < acc:
                    act = i
                    break
            key = (cap, act)
            if key not in cap_cache:
                cap_cache[key] = caption_img(theme, cap, act)
            ci = cap_cache[key]
            pop = ease((ft - start) / 0.12)
            if pop < 1:
                s = 0.85 + 0.15 * pop
                ci2 = ci.resize((max(1, int(ci.width * s)), max(1, int(ci.height * s))))
            else:
                ci2 = ci
            frame.alpha_composite(ci2, (int((SAFE_L + SAFE_R) / 2 - ci2.width / 2), CAP_Y))
        # scene change wipe
        d = ImageDraw.Draw(frame)
        if si > 0 and rel < 0.18:
            x = int(W * rel / 0.18)
            d.rectangle([x - 140, 0, x, H], fill=theme["accent"])
        # progress bar
        d.rectangle([0, 0, int(W * ft / total), 12], fill=theme["accent"])
        ff.stdin.write(frame.convert("RGB").tobytes())
    ff.stdin.close()
    ff.wait()
    assert ff.returncode == 0, "video encode failed"

    # ---- audio: voice track + quiet music, ducked under the voice
    voice_wav = os.path.join(workdir, "voice.wav")
    # build voice with exact scene padding
    inputs, filt = [], []
    for i, sc in enumerate(scenes):
        inputs += ["-i", sc["wav"]]
        filt.append(f"[{i}:a]apad=whole_dur={sc['dur']:.3f}[v{i}]")
    filt.append("".join(f"[v{i}]" for i in range(len(scenes))) + f"concat=n={len(scenes)}:v=0:a=1[vo]")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", *inputs, "-filter_complex", ";".join(filt),
                    "-map", "[vo]", "-ar", "44100", "-ac", "1", voice_wav], check=True)
    music_wav = os.path.join(workdir, "music.wav")
    minfo = music.make(total + 0.5, plan.get("music", {}).get("mood", "upbeat"),
                       int(plan.get("music", {}).get("seed", seed)), music_wav)
    mix = os.path.join(workdir, "mix.wav")
    music_db = float(plan.get("music", {}).get("level_db", -24))
    subprocess.run([
        "ffmpeg", "-y", "-loglevel", "error", "-i", voice_wav, "-i", music_wav, "-filter_complex",
        "[0:a]aformat=channel_layouts=stereo,highpass=f=70,acompressor=threshold=-20dB:ratio=3:attack=5:release=80,"
        "asplit=2[vox][key];"
        f"[1:a]volume={music_db}dB[mus];"
        "[mus][key]sidechaincompress=threshold=0.02:ratio=8:attack=20:release=300[duck];"
        "[vox][duck]amix=inputs=2:duration=first:normalize=0,loudnorm=I=-14:TP=-1.5:LRA=11[out]",
        "-map", "[out]", "-ar", "44100", mix], check=True)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", vid_tmp, "-i", mix, "-c:v", "copy",
                    "-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart", out_mp4], check=True)

    # cover image: the hook frame, without caption
    cover = bg.crop((0, 0, W, H))
    hook = scenes[0]["states"][-1]
    bb = hook.getbbox() or (0, TOP, W, TOP)
    line = plan.get("cover_line")
    lh = 0
    if line:
        cs_, cl_ = tk.fit(line, SAFE_R - SAFE_L - 60, 260, start=84, minimum=48)
        lh = len(cl_) * tk.line_h(cs_) + 60
    # keep everything between y 400 and 1600 so the 3:4 grid crop shows it all
    block_h = (bb[3] - bb[1]) + lh
    scale = min(1.0, 1200 / max(1, block_h))
    if scale < 1:
        hook = hook.resize((int(W * scale), int(H * scale)), Image.LANCZOS)
        bb = hook.getbbox()
        block_h = (bb[3] - bb[1]) + lh
    top = int(400 + (1200 - block_h) / 2)
    cover.alpha_composite(hook, (int((W - hook.width) / 2), top - bb[1]))
    if line:
        d_ = ImageDraw.Draw(cover)
        y_ = top + (bb[3] - bb[1]) + 30
        wmax = max(tk.text_w(l, cs_) for l in cl_) + 60
        rounded(d_, [W / 2 - wmax / 2, y_, W / 2 + wmax / 2, y_ + lh - 30], 30, fill=theme["accent"])
        fg_ = readable((255, 255, 255), theme["accent"], [(0, 0, 0), theme["bg"][0]])
        for j, l in enumerate(cl_):
            tk.draw(d_, (W / 2, y_ + 10 + j * tk.line_h(cs_)), l, cs_, fg_, "sans", anchor="ma")
    cover.convert("RGB").save(os.path.splitext(out_mp4)[0] + "_cover.jpg", quality=90)
    meta = dict(duration=round(total, 2), scenes=[round(s["dur"], 2) for s in scenes], music=minfo,
                voice=plan.get("voice"), theme=plan.get("theme"),
                captions=[(round(a, 2), round(b, 2), c) for s in scenes for (a, b, c) in s["caps"]])
    json.dump(meta, open(os.path.join(workdir, "render.json"), "w"), ensure_ascii=False, indent=1)
    return meta


if __name__ == "__main__":
    m = render(sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4] if len(sys.argv) > 4 else None)
    print(json.dumps({k: m[k] for k in ("duration", "scenes", "music", "voice", "theme")}, ensure_ascii=False))
