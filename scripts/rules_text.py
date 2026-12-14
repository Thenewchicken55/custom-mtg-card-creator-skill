#!/usr/bin/env python3
"""Typeset the rules text of a card whose real picture names the old card.

The build keeps the real card picture, and its rules box is part of it. When
that text writes the original card name ("Mana Crypt deals 3 damage"), the card
reads wrong under its new name. Here the old text is wiped with the box's own
colours and the same words are set again in MPlantin, with the display name.

Geometry follows a standard Magic card: text left and right margin, first line
below the type line, block centred in the space that is left.
"""
import os
import re

from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
FONTS = os.path.join(ROOT, "assets", "fonts")

INK = (26, 22, 20)
SIZES = (31, 30, 29, 28, 27, 26, 25, 24, 23, 22, 21, 20, 19, 18)

SELF = re.compile(r"\b[Tt]his (land|artifact|permanent|spell|card|"
                  r"enchantment|planeswalker)\b")


def _font(size, italic=False):
    name = "mplantin-i.ttf" if italic else "mplantin.ttf"
    return ImageFont.truetype(os.path.join(FONTS, name), size)


def substitute(text, old_name, new_name):
    """Put the display name where the card speaks about itself."""
    if not text:
        return text
    names = [old_name]
    short = old_name.split(",")[0].strip()
    if short != old_name and len(short) > 3:
        names.append(short)   # "Atraxa" for "Atraxa, Grand Unifier"
    out = []
    # quoted text talks about other objects ("Exile this creature"); hands off
    for chunk in re.split(r'("[^"]*")', text):
        if chunk.startswith('"') and chunk.endswith('"'):
            out.append(chunk)
            continue
        for n in names:
            chunk = re.sub(r"(?<![A-Za-z])" + re.escape(n) + r"(?![A-Za-z])",
                           new_name, chunk, flags=re.I)
        chunk = SELF.sub(lambda m: new_name, chunk)
        out.append(chunk)
    return "".join(out)


def text_top(panel, left, right):
    """First row of the printed rules text, below the type line."""
    w, h = panel.size
    d = panel.convert("L").load()
    rows = []
    for y in range(h):
        seg = sorted(d[x, y] for x in range(left, right))
        bg = seg[int(len(seg) * 0.90)]
        rows.append(sum(1 for x in range(left, right) if d[x, y] < bg - 35))
    bands, start = [], None
    for y, c in enumerate(rows):
        if c > 3 and start is None:
            start = y
        elif c <= 3 and start is not None:
            bands.append((start, y - 1))
            start = None
    if start is not None:
        bands.append((start, h - 1))
    bands = [b for b in bands if b[1] - b[0] >= 12]
    if len(bands) >= 2:
        return max(0, bands[1][0] - 5)
    return int(h * 0.22)


def clean_box(panel, top, bottom, block=8):
    """Same box colours without the printed letters.

    Find the dark letters, then paint only those pixels with the colour of the
    box around them. Every small block gives its average colour from the
    pixels that carry no letter, so the box keeps its own tint and the picture
    behind it stays where it was. No ghost of the old text is left behind.
    """
    w = panel.size[0]
    area = panel.crop((0, top, w, bottom)).convert("RGB")
    aw, ah = area.size
    rough = area.filter(ImageFilter.RankFilter(15, int(15 * 15 * 0.80)))
    ap, rp = area.load(), rough.load()
    ink = Image.new("L", (aw, ah), 0)
    ip = ink.load()
    for y in range(ah):
        for x in range(aw):
            p, r = ap[x, y], rp[x, y]
            if p[0] + p[1] + p[2] < r[0] + r[1] + r[2] - 40:
                ip[x, y] = 255
    ink = ink.filter(ImageFilter.MaxFilter(5)).filter(ImageFilter.GaussianBlur(1))

    gw, gh = max(1, aw // block), max(1, ah // block)
    grid = [[None] * gw for _ in range(gh)]
    ipx = ink.load()
    for gy in range(gh):
        for gx in range(gw):
            px = [ap[x, y] for y in range(gy * block, min(ah, gy * block + block))
                  for x in range(gx * block, min(aw, gx * block + block))
                  if ipx[x, y] < 40]
            if px:
                grid[gy][gx] = tuple(sum(p[i] for p in px) // len(px) for i in range(3))
    for _ in range(gw + gh):
        for gy in range(gh):
            for gx in range(gw):
                if grid[gy][gx]:
                    continue
                near = [grid[y][x] for y in (gy - 1, gy + 1) for x in (gx - 1, gx, gx + 1)
                        if 0 <= y < gh and 0 <= x < gw and grid[y][x]]
                near += [grid[gy][x] for x in (gx - 1, gx + 1)
                         if 0 <= x < gw and grid[gy][x]]
                if near:
                    grid[gy][gx] = tuple(sum(p[i] for p in near) // len(near) for i in range(3))
    small = Image.new("RGB", (gw, gh))
    sp = small.load()
    for gy in range(gh):
        for gx in range(gw):
            sp[gx, gy] = grid[gy][gx] or (200, 200, 200)
    fill = small.resize((aw, ah), Image.BICUBIC)
    out = panel.copy()
    out.paste(fill, (0, top), ink)
    return out


def _atoms(text):
    """Words, with mana symbols as their own atoms."""
    out = []
    for word in text.split(" "):
        if not word:
            continue
        out.append(re.findall(r"\{[^}]+\}|[^{]+", word))
    return out


PUNCT = ".,;:!?)\"'"


def _pieces(atom, syms, sym_px):
    """Split one word into text runs and symbols, with their widths."""
    out = []
    prev_sym = False
    for p in atom:
        is_sym = p.startswith("{") and p.endswith("}") and p in syms
        if is_sym:
            gap = sym_px * 0.10 if prev_sym else 0
            out.append([True, p, sym_px + gap])
        elif p:
            out.append([False, p, None])
        prev_sym = is_sym
    return out


def _run_width(draw, atoms, font, syms, sym_px):
    total = 0.0
    for i, atom in enumerate(atoms):
        if i:
            total += draw.textlength(" ", font=font)
        for is_sym, p, w in _pieces(atom, syms, sym_px):
            total += w if is_sym else draw.textlength(p, font=font)
    return total


def _wrap(draw, para, font, syms, sym_px, width):
    lines, line = [], []
    for atom in _atoms(para):
        trial = line + [atom]
        if line and _run_width(draw, trial, font, syms, sym_px) > width:
            lines.append(line)
            line = [atom]
        else:
            line = trial
    if line:
        lines.append(line)
    return lines


def _layout(draw, text, font, syms, sym_px, width):
    blocks = [p for p in text.split("\n") if p.strip()]
    return [_wrap(draw, p, font, syms, sym_px, width) for p in blocks]


def _sym_size(size):
    return max(8, int(round(size * 0.78)))


def fit(draw, text, width, height, syms, max_size=None):
    """Largest standard size whose text fits the box."""
    size = SIZES[0]
    for size in SIZES:
        if max_size and size > max_size:
            continue
        font = _font(size)
        sym_px = _sym_size(size)
        pitch = int(round(size * 1.18))
        layout = _layout(draw, text, font, syms, sym_px, width)
        lines = sum(len(b) for b in layout)
        need = lines * pitch + max(0, len(layout) - 1) * int(pitch * 0.34)
        if need <= height:
            return size, layout, pitch
    return size, layout, pitch


def draw_rules(img, rect, text, symbols=None, ink=INK, italic=False, max_size=None):
    """Set `text` in the rules area. rect = (left, top, right, bottom)."""
    symbols = symbols or {}
    left, top, right, bottom = rect
    width, height = right - left, bottom - top
    draw = ImageDraw.Draw(img)
    size, layout, pitch = fit(draw, text, width, height, symbols, max_size)
    font = _font(size, italic)
    sym_px = _sym_size(size)
    ascent, descent = font.getmetrics()
    lines = sum(len(b) for b in layout)
    total = lines * pitch + max(0, len(layout) - 1) * int(pitch * 0.34)
    y = top + max(0, (height - total) // 2)
    space = draw.textlength(" ", font=font)
    for bi, block in enumerate(layout):
        for line in block:
            x = left
            for ai, atom in enumerate(line):
                if ai:
                    x += space
                for is_sym, p, w in _pieces(atom, symbols, sym_px):
                    if is_sym:
                        im = image_for(symbols[p], sym_px)
                        img.paste(im, (int(round(x)), int(round(y + ascent - sym_px + 1))), im)
                        x += w
                    else:
                        draw.text((x, y), p, font=font, fill=ink)
                        x += draw.textlength(p, font=font)
            y += pitch
        if bi < len(layout) - 1:
            y += int(pitch * 0.34)
    return size


_cache = {}


def image_for(path, px):
    key = (path, px)
    if key not in _cache:
        im = Image.open(path).convert("RGBA")
        _cache[key] = im.resize((px, px), Image.LANCZOS)
    return _cache[key]
