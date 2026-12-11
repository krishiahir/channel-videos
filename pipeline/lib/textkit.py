"""Mixed Hindi + English text drawing for Pillow.

Noto Sans Devanagari has no Latin letters, so text is split into script runs
and each run is drawn with the matching font (raqm shaping must be present for
correct Devanagari conjuncts and matras)."""
import re
from functools import lru_cache

from PIL import ImageFont, features

assert features.check("raqm"), "Pillow needs raqm for correct Hindi shaping"

NOTO = "/usr/share/fonts/truetype/noto/"
FAMILIES = {
    "sans": {"deva": NOTO + "NotoSansDevanagari-Bold.ttf", "latin": NOTO + "NotoSans-Bold.ttf"},
    "sans_reg": {"deva": NOTO + "NotoSansDevanagari-Regular.ttf", "latin": NOTO + "NotoSans-Regular.ttf"},
    "serif": {"deva": NOTO + "NotoSerifDevanagari-Bold.ttf", "latin": NOTO + "NotoSerif-Bold.ttf"},
    "mono": {"deva": NOTO + "NotoSansDevanagari-Regular.ttf", "latin": NOTO + "NotoSansMono-Bold.ttf"},
}
SYMBOL_FONTS = [NOTO + "NotoSansSymbols2-Regular.ttf", NOTO + "NotoSansMath-Regular.ttf",
                NOTO + "NotoSansSymbols-Regular.ttf"]
DEVA = re.compile(r"[ऀ-ॿ‌‍꣠-ꣿ]")


@lru_cache(maxsize=256)
def font(family, script, size):
    if script.startswith("sym"):
        return ImageFont.truetype(SYMBOL_FONTS[int(script[3:])], size)
    return ImageFont.truetype(FAMILIES[family][script], size)


@lru_cache(maxsize=1024)
def _has_glyph(path, ch):
    f = ImageFont.truetype(path, 40)
    missing = f.getmask("\U0010FFFD")
    m = f.getmask(ch)
    return m.size != missing.size or bytes(m) != bytes(missing)


def _script_for_symbol(ch):
    """Latin font if it has the glyph, else the first symbol font that does."""
    if _has_glyph(FAMILIES["sans"]["latin"], ch):
        return None
    for i, p in enumerate(SYMBOL_FONTS):
        try:
            if _has_glyph(p, ch):
                return f"sym{i}"
        except OSError:
            continue
    return None


def runs(text):
    """Split into [(chunk, script)], attaching neutral chars (spaces, digits,
    punctuation) to the run before them."""
    out = []
    for ch in text:
        sym = _script_for_symbol(ch) if ord(ch) > 0x2000 and not DEVA.match(ch) else None
        if sym:
            s = sym
        elif DEVA.match(ch):
            s = "deva"
        elif ch.isalpha():
            s = "latin"
        else:
            s = out[-1][1] if out and not out[-1][1].startswith("sym") else "latin"
        if out and out[-1][1] == s:
            out[-1][0] += ch
        else:
            out.append([ch, s])
    return [(c, s) for c, s in out]


def text_w(text, size, family="sans"):
    w = 0
    for chunk, s in runs(text):
        w += font(family, s, size).getlength(chunk)
    return w


def line_h(size):
    return int(size * 1.45)


def draw(d, xy, text, size, fill, family="sans", stroke=0, stroke_fill=None, anchor="la"):
    """Draw mixed text with its left edge at x and its baseline area at y.
    anchor 'ma' centres the line on x."""
    x, y = xy
    if anchor == "ma":
        x -= text_w(text, size, family) / 2
    base = y + int(size * 1.05)
    for chunk, s in runs(text):
        f = font(family, s, size)
        d.text((x, base), chunk, font=f, fill=fill, anchor="ls",
               stroke_width=stroke, stroke_fill=stroke_fill)
        x += f.getlength(chunk)


POSTPOS = {"के", "की", "का", "को", "में", "पर", "से", "लिए", "तक", "और", "है", "हैं", "है।", "हैं।"}


def _balance(words, size, max_w, family):
    """Best 2-line split: even widths, no line starting with a postposition,
    breaks after a comma preferred."""
    best = None
    for k in range(1, len(words)):
        a, b = " ".join(words[:k]), " ".join(words[k:])
        wa, wb = text_w(a, size, family), text_w(b, size, family)
        if max(wa, wb) > max_w:
            continue
        cost = max(wa, wb)
        if words[k].strip("।,?!") in POSTPOS:
            cost += max_w * 0.6
        if words[k - 1].endswith((",", "।", ":")):
            cost -= max_w * 0.25
        if best is None or cost < best[0]:
            best = (cost, [a, b])
    return best[1] if best else None


def wrap(text, size, max_w, family="sans"):
    lines = _wrap(text, size, max_w, family)
    if len(lines) == 2 and "\n" not in text:
        bal = _balance(text.split(), size, max_w, family)
        if bal:
            return bal
    return lines


def _wrap(text, size, max_w, family="sans"):
    lines = []
    for para in text.split("\n"):
        cur = ""
        for word in para.split(" "):
            test = (cur + " " + word).strip()
            if text_w(test, size, family) <= max_w or not cur:
                cur = test
            else:
                lines.append(cur)
                cur = word
        lines.append(cur)
    return lines


def fit(text, max_w, max_h, start=110, minimum=40, family="sans"):
    """Largest size (and its lines) that fits the box."""
    size = start
    while size > minimum:
        lines = wrap(text, size, max_w, family)
        if len(lines) * line_h(size) <= max_h and all(text_w(l, size, family) <= max_w for l in lines):
            # a slightly smaller size that saves a line reads better than a wrap
            for s2 in range(size - 2, max(minimum, int(size * 0.82)) - 1, -2):
                l2 = wrap(text, s2, max_w, family)
                if len(l2) < len(lines):
                    return s2, l2
            return size, lines
        size -= 4
    return minimum, wrap(text, minimum, max_w, family)
