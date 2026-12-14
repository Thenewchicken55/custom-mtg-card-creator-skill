#!/usr/bin/env python3
"""Build proxy cards from the real card picture.

The frame, fonts, mana symbols, type line and rules text come from the
official card image, so nothing is redrawn. Only two things change:
  * the art window is filled with the picture you picked
  * the card name is written in Beleren, the real Magic title font

Usage:
  python scripts/build_real_cards.py --only 1,2,38
  python scripts/build_real_cards.py --all
"""
import argparse
import glob
import json
import math
import os
import re
import statistics
import sys
import urllib.request

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont, ImageStat

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mtg_symbols      # noqa: E402
import rules_text       # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DATA = os.path.join(ROOT, "data", "cards.json")
CACHE_JSON = os.path.join(ROOT, "data", "scryfall_cache")
CACHE_IMG = os.path.join(ROOT, ".cache", "cards")
VAR_DIR = os.path.join(ROOT, "art", "variants")
PICKS = os.path.join(ROOT, "art", "picks.json")
FONTS = os.path.join(ROOT, "assets", "fonts")
OUT = os.path.join(ROOT, "out", "cards_real")
UA = {"User-Agent": "PersonalProxyBuilder/1.0", "Accept": "application/json"}

TITLE_FONT = os.path.join(FONTS, "beleren-b.ttf")
STYLES = {}
FRAMING = {}
TEXT_FIX = {"cards": [], "flavor": {}}   # cards whose own text says the old name
FOOTER = {}            # cards whose credits sit in a box above the foot strip
ART_RATIO = None       # learned per card from the art crop


def font(size):
    return ImageFont.truetype(TITLE_FONT, size)


def official_png(card):
    """Download (once) and return the official card image."""
    path = os.path.join(CACHE_IMG, "%03d.png" % card["index"])
    if os.path.exists(path):
        return path
    raw = glob.glob(os.path.join(CACHE_JSON, "%03d_*.json" % card["index"]))
    if not raw:
        return None
    data = json.load(open(raw[0]))
    uris = data.get("image_uris") or {}
    url = uris.get("png")
    if not url:
        return None
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=60) as r:
        open(path, "wb").write(r.read())
    return path


def art_crop(card):
    """Download (once) the official art crop: it shows the art window shape."""
    path = os.path.join(CACHE_IMG, "%03d_crop.jpg" % card["index"])
    if os.path.exists(path):
        return Image.open(path).convert("RGB")
    raw = glob.glob(os.path.join(CACHE_JSON, "%03d_*.json" % card["index"]))
    if not raw:
        return None
    data = json.load(open(raw[0]))
    url = (data.get("image_uris") or {}).get("art_crop")
    if not url:
        return None
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=60) as r:
        blob = r.read()
    open(path, "wb").write(blob)
    return Image.open(path).convert("RGB")


def find_art_window(card_img, crop):
    """Find where the art sits inside the card by matching the art crop."""
    card_w, card_h = card_img.size
    cw, ch = crop.size
    ratio = ch / float(cw)

    def search(img, ref, widths, xs, ys, thumb):
        best = None
        for width in widths:
            height = int(width * ratio)
            for y0 in ys:
                for x0 in xs:
                    if x0 + width > img.size[0] or y0 + height > img.size[1] or x0 < 0 or y0 < 0:
                        continue
                    test = img.crop((x0, y0, x0 + width, y0 + height))
                    test = test.resize((thumb, thumb), Image.BILINEAR).convert("L")
                    diff = ImageStat.Stat(ImageChops.difference(test, ref)).mean[0]
                    if best is None or diff < best[0]:
                        best = (diff, x0, y0, width, height)
        return best

    # coarse pass on a small copy, then refine at full size
    scale = 4
    small = card_img.resize((card_w // scale, card_h // scale), Image.BILINEAR)
    ref = crop.resize((24, 24), Image.BILINEAR).convert("L")
    sw, sh = small.size
    if ratio > 1.15:   # tall window (Sagas and similar): it sits on the right
        fracs = (0.26, 0.32, 0.38, 0.44, 0.50)
        xs = [int(sw * f) for f in [0.30 + 0.025 * i for i in range(17)]]
        ys = list(range(int(sh * 0.03), int(sh * 0.42), 2))
    else:
        fracs = (0.80, 0.84, 0.87, 0.90, 0.93)
        xs = [int(sw * f) for f in (0.03, 0.05, 0.065, 0.08, 0.10)]
        ys = list(range(int(sh * 0.03), int(sh * 0.34), 2))
    widths = [int(sw * f) for f in fracs]
    best = search(small, ref, widths, xs, ys, 24)
    if best is None:
        return None

    _, sx0, sy0, sdw, _ = best
    bx = sx0 * scale
    by = sy0 * scale
    bw = sdw * scale
    ref_full = crop.resize((40, 40), Image.BILINEAR).convert("L")
    fine = search(card_img, ref_full,
                  [bw - 12, bw - 6, bw, bw + 6, bw + 12],
                  [bx + d for d in range(-8, 9, 2)],
                  [by + d for d in range(-8, 9, 2)], 40)
    if fine is None:
        fine = best
    diff, x0, y0, w, h = fine
    return x0, y0, x0 + w, y0 + h, diff


def energy_offset(big, w, h, steps=10):
    """Pick the crop offset that keeps the most detail, weighted to the middle."""
    iw, ih = big.size
    ex, ey = iw - w, ih - h
    if ex <= 0 and ey <= 0:
        return 0, 0
    probe = 72
    small = big.convert("L").resize((probe, probe), Image.LANCZOS)
    edges = small.filter(ImageFilter.FIND_EDGES)
    ep = edges.load()
    best = ((ex // 2, ey // 2), -1.0)
    for fy in range(steps + 1):
        for fx in range(steps + 1):
            left = int(max(0, ex) * fx / float(steps))
            top = int(max(0, ey) * fy / float(steps))
            # keep close to the middle of the picture: the artist put it there
            mx = (left + w / 2.0) / iw - 0.5
            my = (top + h / 2.0) / ih - 0.5
            pull = 2.718 ** (-(mx * mx + my * my) / (2 * 0.34 * 0.34))
            sx0 = int(left * probe / float(iw))
            sx1 = max(sx0 + 2, int((left + w) * probe / float(iw)))
            sy0 = int(top * probe / float(ih))
            sy1 = max(sy0 + 2, int((top + h) * probe / float(ih)))
            tot = 0.0
            for yy in range(sy0, sy1):
                for xx in range(sx0, sx1):
                    cx = (xx + 0.5) / (sx1 - sx0) - 0.5
                    cy = (yy + 0.5) / (sy1 - sy0) - 0.5
                    tot += ep[xx, yy] * (1.0 - 0.5 * (cx * cx + cy * cy))
            tot *= pull
            if tot > best[1]:
                best = ((left, top), tot)
    return best[0]


def crop_cover(img, w, h, frame=None):
    """Fill w x h with the picture, centred on what matters."""
    iw, ih = img.size
    zoom = float((frame or {}).get("zoom", 1.0))
    scale = max(w / float(iw), h / float(ih)) * zoom
    nw, nh = max(w, int(iw * scale + 0.5)), max(h, int(ih * scale + 0.5))
    big = img.resize((nw, nh), Image.LANCZOS)
    if frame and "x" in frame and "y" in frame:
        left = int((nw - w) * float(frame["x"]))
        top = int((nh - h) * float(frame["y"]))
    else:
        left, top = energy_offset(big, w, h)
    return big.crop((left, top, left + w, top + h))


def crop_contain(img, w, h):
    """Show the whole picture, on a soft copy of itself, so nothing is cut."""
    bg = crop_cover(img, w, h).filter(ImageFilter.GaussianBlur(max(6, w // 30)))
    bg = Image.eval(bg, lambda v: int(v * 0.45))
    iw, ih = img.size
    scale = min(w / float(iw), h / float(ih))
    fw, fh = max(1, int(iw * scale)), max(1, int(ih * scale))
    fg = img.resize((fw, fh), Image.LANCZOS)
    bg.paste(fg, ((w - fw) // 2, (h - fh) // 2))
    return bg


def crop_extend(img, w, h):
    """Whole picture, wider or taller bands filled with a soft copy of it."""
    iw, ih = img.size
    pic_aspect, win = iw / float(ih), w / float(h)
    bg = crop_cover(img, w, h).filter(ImageFilter.GaussianBlur(max(8, w // 25)))
    bg = Image.eval(bg, lambda v: int(v * 0.55))
    if pic_aspect >= win:
        fw, fh = w, max(1, int(ih * w / float(iw)))
    else:
        fh, fw = h, max(1, int(iw * h / float(ih)))
    fg = img.resize((fw, fh), Image.LANCZOS)
    mask = Image.new("L", (fw, fh), 255)
    fade = max(6, min(fw, fh) // 18)
    md = ImageDraw.Draw(mask)
    for i in range(fade):
        v = int(255 * i / float(fade))
        md.rectangle([i, i, fw - 1 - i, fh - 1 - i], outline=v)
    mask = mask.filter(ImageFilter.GaussianBlur(fade // 2 + 1))
    bg.paste(fg, ((w - fw) // 2, (h - fh) // 2), mask)
    return bg


def place_art(card_img, w, h, art, card_index=None, at=(0, 0)):
    frame = FRAMING.get(str(card_index), {})
    fit = frame.get("fit", "cover")
    if fit == "contain":
        pic = crop_contain(art, w, h)
    elif fit == "extend":
        pic = crop_extend(art, w, h)
    else:
        pic = crop_cover(art, w, h, frame)
    card_img.paste(pic, at)


def fill_art(card_img, box, art, card_index=None):
    x0, y0, x1, y1 = box
    place_art(card_img, x1 - x0, y1 - y0, art, card_index, at=(x0, y0))


def band_colour(card_img, y0, y1, x0, x1):
    """Middle colour of the title band, so the cover blends in."""
    strip = card_img.crop((x0, y0, x1, y1)).resize((24, 6), Image.LANCZOS)
    px = list(strip.getdata())
    return tuple(int(statistics.median([p[i] for p in px])) for i in range(3))


def cover(img, w, h):
    return crop_cover(img, w, h)


def row_medians(img, x0, y0, x1, y1):
    """One column of middle colours: the clean background of every row."""
    src = img.crop((x0, y0, x1, y1))
    sw, sh = src.size
    col = Image.new("RGB", (1, sh))
    sp = src.load()
    cp = col.load()
    for yy in range(sh):
        px = sorted(sp[xx, yy] for xx in range(sw))
        cp[0, yy] = px[len(px) // 2]
    return col


def stretch_fill(card_img, x0, y0, x1, y1, feather=2, col=None):
    """Paint an area with its own colours: keep the rows, stretch them wide.

    The middle colour of each row wins, so text in the area disappears and the
    gradient of the frame stays."""
    if col is None:
        col = row_medians(card_img, x0, y0, x1, y1)
    fill = col.resize((x1 - x0, y1 - y0), Image.LANCZOS)
    if max(ImageStat.Stat(fill).stddev) > 3:
        fill = fill.filter(ImageFilter.GaussianBlur(1.2))
    mask = Image.new("L", fill.size, 0)
    md = ImageDraw.Draw(mask)
    md.rectangle([1, 1, fill.size[0] - 2, fill.size[1] - 2], fill=255)
    mask = mask.filter(ImageFilter.GaussianBlur(feather))
    card_img.paste(fill, (x0, y0), mask)
    return fill


def text_on(bg):
    """Dark text on a light band, light text on a dark band."""
    return (246, 243, 236) if sum(bg) / 3.0 < 115 else (17, 15, 12)


def bottom_band(orig):
    """The dark strip at the foot of the card: set code, artist, copyright.

    It is found from the picture itself: the strip runs unbroken to the bottom
    edge, so it starts where the dark rows stop going all the way down.
    """
    w, h = orig.size
    px = orig.convert("RGB").load()
    xs = list(range(int(w * 0.06), int(w * 0.94), 4))
    # away from the very edge, where the card's own border line is
    foot = [px[x, y] for x in xs for y in range(h - 26, h - 8)]
    band = tuple(sorted(p[i] for p in foot)[len(foot) // 2] for i in range(3))

    def is_band(y):
        near = 0
        for x in xs:
            p = px[x, y]
            if abs(p[0] - band[0]) + abs(p[1] - band[1]) + abs(p[2] - band[2]) < 150:
                near += 1
        return near > 0.55 * len(xs)

    y = h - 6
    while y > int(h * 0.86) and is_band(y):
        y -= 1
    return y + 1


def text_foot(orig):
    """Lowest row of the printed rules text: pale page, dark letters.

    The foot of the card must start below it, or the last line of the card's
    own text loses its lower half.
    """
    w, h = orig.size
    g = orig.convert("L").load()
    xs = list(range(int(w * 0.09), int(w * 0.60), 3))
    low = None
    for y in range(int(h * 0.84), h - 3):
        row = [g[x, y] for x in xs]
        med = sorted(row)[len(row) // 2]
        if med > 120 and sum(1 for v in row if v < 90) > 2:
            low = y
    return low


def column_rows(g, x, y0, y1):
    """One column of grey values, smoothed over 15 rows.

    The strip carries pale credits and the power box carries digits. Both are
    thin next to the strip itself, so the smoothing drops them and what stays
    is the strip's own dark body.
    """
    col = [g[x, y] for y in range(y0, y1)]
    n = len(col)
    out = []
    for i in range(n):
        win = col[max(0, i - 7):i + 8]
        out.append(sorted(win)[len(win) // 2])
    return out


def pt_box(orig, card):
    """The printed power/toughness box, found with the same foot row as the wash.

    The box overlaps the lower right corner of the text box, so the picture laid
    behind the panel and the panel blend both run over it. It is part of the
    frame and must come back exactly as printed, digits and all.
    """
    s = (card or {}).get("scryfall") or {}
    if s.get("power") is None or s.get("toughness") is None:
        return None                       # no box on this card: nothing to keep
    # the box hangs a little above the strip, so the search starts just over
    # that row; on the frames where the picture runs behind the box a band that
    # starts higher swallows the pale text box and the box is never found
    return power_box(orig, band_row(orig) - 20)


def band_row(orig):
    """The row where the foot strip starts, from the width of the card.

    The strip is dark across almost all of the card, so the row's own median is
    the plain test. A column by column test alone fails where the frame has a
    picture over it, as a full art card has: there the column never sees a pale
    text box above the strip and reports the strip far too low.
    """
    w, h = orig.size
    g = orig.convert("L").load()
    xs = range(int(w * 0.15), int(w * 0.85), 3)
    n = len(list(xs))
    for y in range(int(h * 0.86), h - 14):
        row = sorted(g[x, y] for x in range(int(w * 0.15), int(w * 0.85), 3))
        if row[n // 2] < 80 and row[int(n * 0.8)] < 110:
            return y
    return int(h * 0.94)


def strip_profile(orig, top):
    """Top of the washed strip for every column, smoothed, and its highest row.

    The top edge follows the printed frame column by column, so a frame that
    dips into the foot does not leave its pale wedge behind the source line.
    A column that reports the strip much lower than the card as a whole is a
    failed read, and is pulled back to the card's own row.
    """
    h = orig.size[1]
    low = text_foot(orig)
    floor = max(top, low + 3) if low else top
    band = max(floor, band_row(orig))
    tops = []
    for t in strip_tops(orig, top):
        t = max(t, floor)
        tops.append(band + 2 if t > band + 30 else t)
    if not tops:
        return None, top
    win = 21
    smooth = []
    for i in range(len(tops)):
        around = sorted(tops[max(0, i - win):i + win + 1])
        smooth.append(around[len(around) // 2])
    tops = [max(floor, min(smooth[max(0, i - 3):i + 4])) for i in range(len(smooth))]
    return tops, min(tops)


def strip_tops(orig, top):
    """Top of the foot strip for every column, from x 0.012 to 0.988 of the card.

    The rules box above it ends in a curve, so a single row for the whole card
    cuts into the box at the sides and leaves credits at the top in the middle.
    A column is inside the strip when most of the rows below it are dark, and
    the power box counts as inside it: its own light face must never be washed.
    """
    w, h = orig.size
    g = orig.convert("L").load()
    x0, x1 = int(w * 0.012), int(w * 0.988)
    lo = int(h * 0.86)
    out = []
    for x in range(x0, x1):
        sm = column_rows(g, x, lo, h - 2)
        n = len(sm)
        st = top
        for i in range(6, n - 12):
            if sm[i] > 110:
                continue
            pale = sum(1 for j in range(i - 6, i) if sm[j] > 140)
            dark = sum(1 for j in range(i, min(n, i + 40)) if sm[j] < 120)
            if pale >= 5 and dark > 0.8 * min(40, n - i):
                st = lo + i
                break
        out.append(max(lo, min(st, h - 4)))
    return out


def power_box(orig, top):
    """The power/toughness box in the foot of the card, as (x0, y0, x1, y1).

    Its face is a block of light, but the digits stand in it, so no column is
    solid light from top to bottom. A column counts when a good part of the
    strip band is light, and the box is the run of such columns at the right
    end. The light is measured against the strip's own grey, not a fixed value:
    on a dark frame the box is the only bright shape there, and an earlier test
    with a fixed grey found nothing on those cards, so their numbers were washed
    over and cut in half.
    """
    w, h = orig.size
    g = orig.convert("L").load()
    y0, y1 = max(0, top), h - 3
    rows = y1 - y0
    band = [g[x, y] for x in range(int(w * 0.30), int(w * 0.70), 3)
            for y in range(y0, y1, 3)]
    med = sorted(band)[len(band) // 2]
    bright = max(140, med + 70)
    counts = {}
    for x in range(int(w * 0.55), w - 6):
        counts[x] = sum(1 for y in range(y0, y1) if g[x, y] > bright)
    if not counts:
        return None
    best = max(counts.values())
    if best < max(8, rows * 0.15):
        return None
    need = max(8, int(best * 0.55))
    xs = sorted(x for x, n in counts.items() if n >= need)
    groups, cur = [], [xs[0]]
    for x in xs[1:]:
        if x - cur[-1] <= 6:
            cur.append(x)
        else:
            groups.append(cur)
            cur = [x]
    groups.append(cur)
    groups = [gp for gp in groups if w * 0.02 <= gp[-1] - gp[0] <= w * 0.24]
    if not groups:
        return None
    grp = groups[-1]                       # the box sits at the right end
    lit = [sum(1 for x in grp if g[x, y] > bright) / float(len(grp))
           for y in range(y0, y1)]
    start = None
    for i, v in enumerate(lit):
        if v > 0.6:
            start = i
            break
    if start is None:
        return None
    # down the box face: the digits make rows of mixed light, and the strip
    # below it is dark for all of the columns
    end = start + 1
    quiet = 0
    for i in range(start + 1, len(lit)):
        quiet = quiet + 1 if lit[i] < 0.15 else 0
        if quiet >= 4:
            break
        end = i + 1
    if end - start < 8:
        return None
    y_top, y_bot = y0 + start, y0 + end
    # the rounded corners have fewer light rows, so the face is widened while
    # its own rows are still light: the left digit must be inside the box
    edge = (y_bot - y_top) * 0.3

    def face(x):        # a stroke of a digit still leaves this much face, and the
        # face runs down to the box's own bottom, unlike the printed credits
        ys = [y for y in range(y_top, y_bot) if g[x, y] > bright]
        return len(ys) >= edge and ys[-1] >= y_bot - 10

    def walk(cur, step):
        last, gap, x = cur, 0, cur
        while 2 < x + step < w - 3 and gap <= 4 and abs(x - cur) < w * 0.26:
            x += step
            if face(x):
                last, gap = x, 0
            else:
                gap += 1
        return last

    x_lo, x_hi = walk(grp[0], -1), walk(grp[-1], 1)
    return (x_lo, y_top, x_hi + 1, y_bot)


def erase_text_rows(card_img, y0, y1, x0, x1, skip=None, limit=80):
    """Take the lettering off a few rows and leave the picture behind it.

    Each run of letters is painted over with a fade from the pixels on either
    side of it, so the frame's texture stays and no flat patch shows. A run
    wider than 40 px is filled with the row's own colour instead.
    """
    px = card_img.load()
    for y in range(y0, y1):
        if skip and skip[1] <= y < skip[3]:
            xs = list(range(x0, skip[0])) + list(range(skip[2], x1))
        else:
            xs = list(range(x0, x1))
        for part in split_runs(xs):
            row = [px[x, y] for x in part]
            med = tuple(sorted(p[i] for p in row)[len(row) // 2] for i in range(3))
            ink = [sum(abs(p[i] - med[i]) for i in range(3)) > limit for p in row]
            x = 0
            while x < len(row):
                if not ink[x]:
                    x += 1
                    continue
                start = x
                while x < len(row) and ink[x]:
                    x += 1
                left = row[start - 1] if start > 0 else row[x] if x < len(row) else med
                right = row[x] if x < len(row) else left
                span = x - start
                for i in range(span):
                    t = (i + 1) / (span + 1.0)
                    p = (med if span > 40 else
                         tuple(int(left[c] + (right[c] - left[c]) * t) for c in range(3)))
                    px[part[start + i], y] = p


def split_runs(xs):
    """Groups of neighbouring x values, so a gap is never painted across."""
    if not xs:
        return []
    out, cur = [], [xs[0]]
    for x in xs[1:]:
        if x - cur[-1] <= 1:
            cur.append(x)
        else:
            out.append(cur)
            cur = [x]
    out.append(cur)
    return out


def draw_source(card_img, card, orig=None, box=None):
    """Foot of the card: the source of the picture, and nothing else.

    The printed foot carries a set code, the artist and a copyright line. Those
    belong to the original card, so the lettering is taken off and only our line
    is set. The power box comes back untouched.

    The wash takes its colours from the printed card, never from the finished
    one: in full art the picture lies under the foot, and a wash built from the
    picture left its light and dark bands behind the line.
    """
    w_img, h_img = card_img.size
    base = orig if orig is not None else card_img
    top = bottom_band(orig) if orig is not None else int(h_img * 0.915)
    top = max(int(h_img * 0.86), min(top, int(h_img * 0.955)))
    x0, x1 = int(w_img * 0.012), int(w_img * 0.988)

    # a few frames keep their credits in a box of their own, above the strip:
    # data/footer.json gives those cards the rows to wash
    band = FOOTER.get(str(card["index"]))
    if band:
        top = int(h_img * float(band))

    # wash the foot with its own colours, top edge following the strip column by
    # column, and never above the last line of the card's own text
    if orig is not None and not band:
        tops, mtop = strip_profile(orig, top)
        top = mtop
    else:
        tops = None
    mid = top
    pbox = pt_box(orig, card) if orig is not None else None
    col = row_medians(base, x0 + 3, mid + 2, x1 - 3, h_img - 1)
    col = col.resize((1, max(2, (h_img - top) // 5)), Image.BICUBIC)
    col = col.resize((1, h_img - top), Image.BICUBIC)
    fill = col.resize((x1 - x0, h_img - top), Image.LANCZOS)
    mask = Image.new("L", fill.size, 0)
    md = ImageDraw.Draw(mask)
    for i in range(x1 - x0):
        st = tops[i] if tops else top
        md.line([(i, max(0, st - top)), (i, h_img - top - 1)], fill=255)
    if pbox:
        # whatever the strip's profile says, the power box keeps its own rows:
        # washing its lower half cut the numbers in two
        bx0, by0, bx1, by1 = pbox
        md.rectangle([bx0 - 3 - x0, by0 - 3 - top, bx1 + 2 - x0, by1 + 2 - top],
                     fill=0)
    if orig is not None:
        alpha = orig.convert("RGBA").split()[-1].crop((x0, top, x1, h_img))
        mask = Image.composite(mask, Image.new("L", mask.size, 0),
                               alpha.point(lambda v: 255 if v > 40 else 0))
        if pbox:
            mm = ImageDraw.Draw(mask)
            bx0, by0, bx1, by1 = pbox
            mm.rectangle([bx0 - 3 - x0, by0 - 3 - top, bx1 + 2 - x0, by1 + 2 - top],
                         fill=0)
    card_img.paste(fill, (x0, top), mask)
    bg = col.getpixel((0, max(0, (h_img - top) // 2)))

    line_top, line_bottom = top, h_img - 4
    text = "%s \u2014 %s" % (card["franchise"].upper(), card["character"])
    draw = ImageDraw.Draw(card_img)
    path = os.path.join(FONTS, "gotham-medium.ttf")
    # the power box keeps its own rows: the line stops short of it
    limit = int(w_img * 0.90)
    if pbox and pbox[0] > int(w_img * 0.55):
        limit = min(limit, pbox[0] - 10)
    base_x = int(w_img * 0.032)
    size = int(h_img * 0.0165)
    f = ImageFont.truetype(path, size)
    tb = draw.textbbox((0, 0), text, font=f)
    ty = line_top + (line_bottom - line_top) // 2 - (tb[3] - tb[1]) // 2 - tb[1]
    room = max(40, limit - base_x - 6)
    while size > 8:
        f = ImageFont.truetype(path, size)
        if draw.textbbox((0, 0), text, font=f)[2] <= room:
            break
        size -= 1
    f = ImageFont.truetype(path, size)
    tb = draw.textbbox((0, 0), text, font=f)
    ty = line_top + (line_bottom - line_top) // 2 - (tb[3] - tb[1]) // 2 - tb[1]
    tw = draw.textbbox((0, 0), text, font=f)[2]
    # a frame may dip into the strip at the left, and the first letters on the
    # pale frame look cut off: the line starts where the whole of it is strip
    line_x = base_x
    if tops:
        for cand in range(base_x, max(base_x + 1, limit - tw)):
            lo, hi = cand - x0, cand + tw - x0
            if lo < 0 or hi >= len(tops):
                continue
            if all(tops[i] <= ty - 3 for i in range(lo, hi + 1, 2)):
                line_x = cand
                break
    ink = text_on(bg) if line_top == top else text_on(
        band_colour(card_img, line_top, line_bottom, x0 + 4, x1 - 4))
    draw.text((line_x, ty), text, font=f, fill=ink)
    return {"x": line_x, "y": ty, "w": tw, "h": tb[3] - tb[1], "size": size,
            "text": text, "room": room}


def paste_diff(card_img, orig, col_fill, x0, y0, x1, y1, limit=22):
    """Bring back what stands out from the bar: the mana box and its symbols."""
    fp = col_fill.load()
    src = orig.load()
    dst = card_img.load()
    for x in range(x0, x1):
        for y in range(y0, y1):
            p = src[x, y]
            r = fp[0, y - y0]
            if (abs(p[0] - r[0]) + abs(p[1] - r[1]) + abs(p[2] - r[2])) > limit * 3:
                dst[x, y] = p


def clean_strip(card_img, col_fill, x0, x1, y0, y1, limit=70):
    """Wipe left-over bits of the old name with the bar's own colour."""
    fp = col_fill.load()
    px = card_img.load()
    for x in range(x0, min(x1, card_img.size[0])):
        for y in range(y0, y1):
            p = px[x, y]
            r = fp[0, y - y0]
            if (abs(p[0] - r[0]) + abs(p[1] - r[1]) + abs(p[2] - r[2])) > limit * 3:
                px[x, y] = r


def bar_shape(orig, left, top, right, bottom, radius):
    """Rect, mask and body of a bar with even rounded ends.

    The mask is drawn from the bar's own size, not from its pixels: the flood
    fill's edge follows the antialiasing and looks ragged and cut.
    """
    bw = orig.size[0]
    rx0, ry0 = max(0, left - 4), max(0, top - 4)
    rx1, ry1 = min(bw, right + 5), min(orig.size[1], bottom + 5)
    mask = Image.new("L", (rx1 - rx0, ry1 - ry0), 0)
    ImageDraw.Draw(mask).rounded_rectangle(
        [left - rx0, top - ry0, right - rx0, bottom - ry0],
        radius=max(2, radius), fill=255)
    return (rx0, ry0, rx1, ry1), mask.filter(ImageFilter.GaussianBlur(0.8)), \
        (left, top, right, bottom, radius)


def title_bar(orig, y0, y1):
    """The real name bar alone: its size, a clean shape, and its body.

    Returns (rect, mask, body). A flood fill inside the bar's dark outline gives
    its size and its corner radius; the mask is then a rounded rectangle of that
    size, so the ends come out even. Following the flood fill's own edge left a
    ragged end that read as a cut-off bar.
    """
    w = orig.size[0]
    band = orig.convert("L").crop((0, y0, w, y1))
    bw, bh = band.size
    p = band.load()
    sy = bh // 2
    start = None
    for dx in range(0, bw // 2):
        for x in (bw // 2 + dx, bw // 2 - dx):
            if 0 <= x < bw and p[x, sy] > 100:
                start = (x, sy)
                break
        if start:
            break

    def guessed():
        left, right = int(w * 0.055), int(w * 0.945)
        top, bottom = max(1, int(bh * 0.05)), min(bh - 1, int(bh * 0.95))
        return bar_shape(orig, left, top, right, bottom, max(2, int((bottom - top) * 0.45)))

    if not start:
        return guessed()
    seen = set([start])
    stack = [start]
    minx, maxx, miny, maxy = start[0], start[0], sy, sy
    while stack:
        x, y = stack.pop()
        minx, maxx = min(minx, x), max(maxx, x)
        miny, maxy = min(miny, y), max(maxy, y)
        for nx, ny in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
            if 0 <= nx < bw and 0 <= ny < bh and (nx, ny) not in seen and p[nx, ny] > 100:
                seen.add((nx, ny))
                stack.append((nx, ny))
    # a light card lets the fill run out of the bar and over the whole band:
    # a bar wider than the card or than the band is no bar
    if (maxx - minx < w * 0.5 or maxy - miny < bh * 0.4
            or maxx - minx > w * 0.93 or maxy - miny > bh * 0.92):
        return guessed()
    spans = {}
    for (x, y) in seen:
        lo, hi = spans.get(y, (x, x))
        spans[y] = (min(lo, x), max(hi, x))
    rows = sorted(spans)
    left = min(spans[y][0] for y in rows)
    right = max(spans[y][1] for y in rows)
    top, bottom = rows[0], rows[-1]
    full = right - left + 1
    # the face's rows curve in at both ends: the radius is the one whose curve
    # matches them, so the drawn ends sit where the printed ones do
    best = None
    for r in range(max(3, int((bottom - top) * 0.25)), max(4, int((bottom - top) * 0.60))):
        err = 0.0
        for y in rows:
            d = min(y - top, bottom - y)
            pred = full if d >= r else full - 2 * (r - math.sqrt(max(0, r * r - (r - d) ** 2)))
            err += abs(pred - (spans[y][1] - spans[y][0] + 1))
        if best is None or err < best[0]:
            best = (err, r)
    radius = best[1] if best else max(3, int((bottom - top) * 0.42))
    return bar_shape(orig, left, top, right, bottom, radius)


def clean_run(bar, y0, y1, pad):
    """Widest stretch of the bar's face with no letters on it.

    A column carries a letter when its pixels stand out from the colours of
    their own row: the letters are ink, the bar's texture is not. Comparing
    neighbours instead marked every column of a textured bar as ink, and the
    name came back tiled across the card.
    """
    bw, bh = bar.size
    if not (0 <= y0 < y1 <= bh) or bw - 2 * pad < 8:
        return None
    px = bar.load()
    xs = list(range(pad, bw - pad))
    rows = {}
    for y in range(y0, y1):
        row = [px[x, y] for x in xs]
        rows[y] = tuple(sorted(p[c] for p in row)[len(row) // 2] for c in range(3))
    ink = {}
    for x in xs:
        hit = 0
        for y in range(y0, y1):
            p, m = px[x, y], rows[y]
            if abs(p[0] - m[0]) + abs(p[1] - m[1]) + abs(p[2] - m[2]) > 60 * 3:
                hit += 1
        ink[x] = hit > 0.2 * (y1 - y0)
    best, start = None, None
    for x in xs:
        if not ink[x] and start is None:
            start = x
        elif ink[x] and start is not None:
            run = (start, x - 1)
            if best is None or run[1] - run[0] > best[1] - best[0]:
                best = run
            start = None
    if start is not None:
        run = (start, xs[-1])
        if best is None or run[1] - run[0] > best[1] - best[0]:
            best = run
    return best


def mix(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def mana_box_left(bar, col, bt, bb, symbols=1):
    """Where the printed mana box begins: its own left edge on the bar.

    The box is a plaque of its own colour with its symbols inside it, so its
    columns stand out from the bar's shading. Reading the edge from the card
    keeps the real box: its shape, its size and the printed symbols with the
    card's own numbers, not a second font.

    A printed box is about this wide per symbol, so a reading that is far from
    it is no box: then None asks for the size Scryfall's cost gives us.
    """
    px = bar.load()
    cp = col.load()
    bw, bh = bar.size
    inner = bb - bt
    if inner < 8 or bw < 40:
        return None
    want = (0.64 * max(1, symbols) + 0.05) * inner

    def fits(left):
        return left and abs((bw - left) - want) < 0.25 * want

    # the box's own wall: a dark line most of the bar's height tall. The chips
    # are round, so their edges never run the full height.
    lum = bar.convert("L").load()
    for x in range(int(bw * 0.55), bw - 2):
        run = best = 0
        for y in range(bt, bb):
            if lum[x, y] < 125:
                run += 1
                best = max(best, run)
            else:
                run = 0
        if best >= 0.8 * inner:
            return x if fits(x) else None
    tall = max(2, int(inner * 0.05))
    busy = []
    for x in range(int(bw * 0.45), bw - 2):
        n = 0
        for y in range(bt, bb):
            p, r = px[x, y], cp[0, y - bt]
            if abs(p[0] - r[0]) + abs(p[1] - r[1]) + abs(p[2] - r[2]) > 55 * 3:
                n += 1
        if n >= tall:
            busy.append(x)
    if not busy:
        return None
    groups, cur = [], [busy[0]]
    for x in busy[1:]:
        if x - cur[-1] <= 10:
            cur.append(x)
        else:
            groups.append(cur)
            cur = [x]
    groups.append(cur)
    # the box sits at the bar's right end: take the widest group that reaches it
    near = [g for g in groups if g[-1] > bw - int(bw * 0.20)]
    if not near:
        return None
    grp = max(near, key=len)
    if len(grp) < 3:
        return None
    return grp[0] if fits(grp[0]) else None


def draw_title(card_img, orig, display_name, art_top, full=False, mana_cost=None):
    """Put the real name bar back on the picture, with the new name on it.

    The bar is pasted with its own outline and nothing of the frame around it,
    so the picture stays visible right up to the bar's edge. The old name is
    washed off inside the bar; the mana box and the bar's ends come back
    untouched from the real card.
    """
    w_img, h_img = card_img.size
    y0, y1 = int(w_img * 0.056), art_top - 2
    if y1 - y0 < 24:
        y0, y1 = art_top - 30, art_top - 2
    (rx0, ry0, rx1, ry1), mask, body = title_bar(orig, y0, y1)
    bar = orig.crop((rx0, y0 + ry0, rx1, y0 + ry1))
    bw, bh = bar.size
    bl, bt, br, bb, rad = body
    bl, bt, br, bb = bl - rx0, bt - ry0, br - rx0, bb - ry0   # inside the patch
    inset = max(2, int(w_img * 0.005))
    inset = max(1, min(inset, (bb - bt) // 6))

    # where the new name may go: up to the printed mana box, which stays as it
    # is, so its numbers keep the card's own font and its plaque its shape
    x1 = rx0 + br - inset
    run = clean_run(bar, bt, bb, max(4, int(bw * 0.02)))
    if run and run[1] - run[0] > 8:
        col_lo, col_hi = run[0] + 2, run[1] - 1
    else:
        col_lo, col_hi = bl + inset, br - inset
    col = row_medians(bar, col_lo, bt, col_hi, bb)
    # a textured bar gives one streak per row: keep its shading, drop the streaks
    col = col.resize((1, max(2, (bb - bt) // 6)), Image.BICUBIC)
    col = col.resize((1, bb - bt), Image.BICUBIC)
    col = col.filter(ImageFilter.GaussianBlur(0.6))
    if mana_cost:
        syms = len(re.findall(r"\{[^}]+\}", mana_cost))
        left = mana_box_left(bar, col, inset, syms)
        if not left:
            # a bar the fill cannot read: keep room for the box from Scryfall's
            # symbol count, so the old name still goes
            left = int(br - inset - (0.64 * syms + 0.05) * (bb - bt))
        x1 = rx0 + max(bl + inset + 4, left - 1)

    # The whole face of the bar is laid with one clean column of it, ends
    # included: the bar then reads as one even piece. The printed mana box is
    # put back on top afterwards, so the join is the box's own dark wall and no
    # straight cut shows between the name and the box.
    fill = col.resize((bw, bb - bt), Image.LANCZOS)
    wash = Image.new("L", (bw, bh), 0)
    ImageDraw.Draw(wash).rounded_rectangle(
        [bl + inset, bt + inset, br - inset, bb - inset],
        radius=max(2, rad - inset), fill=255)
    bar.paste(fill, (0, bt), wash.crop((0, bt, bw, bb)))
    if mana_cost:
        wall = max(bl + inset + 5, x1 - rx0)
        if wall < br - 6:
            # the box comes back with its own wall and outline: the fade ends
            # on the wall, so that dark line stays crisp and hides the join
            soft = 5
            keep = orig.crop((rx0 + wall - soft, y0 + ry0 + bt, rx0 + br, y0 + ry0 + bb))
            fmask = Image.new("L", keep.size, 255)
            fd = ImageDraw.Draw(fmask)
            for i in range(soft):
                fd.line([(i, 0), (i, keep.size[1])], fill=int(255 * (i + 1) / float(soft)))
            bar.paste(keep, (wall - soft, bt), fmask)
            x1 = rx0 + wall - int(w_img * 0.008)

    bg = band_colour(bar, bt, bb, bl + 4, min(br, x1 - rx0))
    x0 = rx0 + bl + inset + max(2, int(w_img * 0.010))
    card_img.paste(bar, (rx0, y0 + ry0), mask)
    draw = ImageDraw.Draw(card_img)
    avail = max(20, (x1 - x0) - 10)
    size = int(w_img * 0.052)
    while size > 15:
        f = font(size)
        if draw.textbbox((0, 0), display_name, font=f)[2] <= avail:
            break
        size -= 1
    f = font(size)
    tb = draw.textbbox((0, 0), display_name, font=f)
    ty = y0 + ry0 + bt + (bb - bt - (tb[3] - tb[1])) // 2 - tb[1] - int(w_img * 0.002)
    draw.text((x0, ty), display_name, font=f, fill=text_on(bg))


def identity_plate(size, box, real_name):
    """The "based on <card>" strip as its own layer.

    The studio shows a card over a live picture and cuts the art window out of
    it, so the strip cannot be pixels of the painted card: as pixels it went
    away with the window, and the line was missing from the page while it sat
    on the printed card.
    """
    x0, y0, x1, y1 = box
    card_w = size[0]
    strip_h = max(20, int(card_w * 0.042))
    pad = max(6, int(card_w * 0.010))
    plate = Image.new("RGBA", size, (0, 0, 0, 0))
    d = ImageDraw.Draw(plate)
    text = "based on %s" % real_name
    size_ = max(14, int(strip_h * 0.66))
    room = x1 - x0 - 2 * pad
    while size_ > 9:
        f = ImageFont.truetype(os.path.join(FONTS, "mplantin-i.ttf"), size_)
        if d.textbbox((0, 0), text, font=f)[2] <= room - 2 * pad:
            break
        size_ -= 1
    tw = d.textbbox((0, 0), text, font=f)[2]
    sw, sh = min(tw + 2 * pad, room), strip_h
    sx, sy = x0 + pad, y1 - sh - pad
    d.rounded_rectangle([sx, sy, sx + sw, sy + sh], radius=max(3, sh // 3),
                        fill=(12, 11, 10, 165))
    d.text((sx + pad, sy + (sh - size_) // 2 - 2), text, font=f,
           fill=(246, 243, 235, 240))
    return plate


def draw_identity(card_img, box, real_name):
    """Small strip inside the art: the real card name stays readable."""
    plate = identity_plate(card_img.size, box, real_name)
    card_img.paste(Image.alpha_composite(card_img.convert("RGBA"), plate).convert("RGB"),
                   (0, 0))


def picture_is_plain(art):
    """True for pictures with a flat white (or very light) background."""
    small = art.resize((60, 60), Image.LANCZOS)
    w, h = small.size
    ring = []
    for x in range(w):
        ring.append(small.getpixel((x, 0)))
        ring.append(small.getpixel((x, h - 1)))
    for y in range(h):
        ring.append(small.getpixel((0, y)))
        ring.append(small.getpixel((w - 1, y)))
    grey = [sum(p) / 3.0 for p in ring]
    mean = sum(grey) / len(grey)
    var = sum((g - mean) ** 2 for g in grey) / len(grey)
    return mean > 232 and var < 900


def choose_style(card, art, box, h_img, styles):
    """Pick the look for one card: full art unless it would read badly."""
    chosen = styles.get(str(card["index"]))
    if chosen in ("window", "full"):
        return chosen
    if h_img - box[3] < h_img * 0.30:   # rules text is not below the art (Sagas)
        return "window"
    if picture_is_plain(art):
        return "window"
    return "full"


def build(card, picks, style="window"):
    png = official_png(card)
    if not png:
        return None, "no official image", None
    orig = Image.open(png).convert("RGB")
    crop = art_crop(card)
    if crop is None:
        return None, "no art crop", None

    box = find_art_window(orig, crop)
    if box is None:
        return None, "art window not found", None
    x0, y0, x1, y1, diff = box

    variant = picks.get(str(card["index"]), 1)
    art_path = os.path.join(VAR_DIR, "%03d" % card["index"], "%02d.jpg" % variant)
    if not os.path.exists(art_path):
        return None, "no picture picked", None
    art = Image.open(art_path).convert("RGB")

    if style == "auto":
        style = choose_style(card, art, box, orig.size[1], STYLES)
    if style == "full":
        img = full_art_card(orig, box, card["display_name"], card["scryfall"]["name"], art,
                            card["index"], card["scryfall"].get("mana_cost"))
    else:
        img = orig.copy()
        fill_art(img, (x0, y0, x1, y1), art, card["index"])
        if text_fix(card["index"]):
            (px0, py0, px1, py1), (top, bottom), _ = text_area(orig, box)
            img.paste(rules_text.clean_box(img.crop((px0, py0, px1, py1)), top, bottom),
                      (px0, py0))
        draw_title(img, orig, card["display_name"], y0,
                   mana_cost=card["scryfall"].get("mana_cost"))
        draw_identity(img, (x0, y0, x1, y1), card["scryfall"]["name"])
    if str(card["index"]) in TEXT_FIX.get("saga", {}):
        draw_saga_text(img, orig, box, card)
    elif text_fix(card["index"]):
        draw_fixed_text(img, orig, box, card)
    # the power box belongs to the frame: put the printed one back before the
    # foot is set, or the numbers come back blended into the picture
    ptb = pt_box(orig, card)
    if ptb:
        img.paste(orig.crop(ptb), ptb[:2])
    foot = draw_source(img, card, orig, box)
    return img, "ok (match %.1f)" % diff, foot


PANEL_ALPHA = 0.86   # how much of the real text box covers the picture
PANEL_LIFT = 40      # lightens the picture behind the box


def rounded_mask(size, radius, feather=2):
    """Soft rounded rectangle, for panels that sit on top of the picture."""
    mask = Image.new("L", size, 0)
    d = ImageDraw.Draw(mask)
    d.rounded_rectangle([0, 0, size[0] - 1, size[1] - 1], radius=radius, fill=255)
    if feather:
        mask = mask.filter(ImageFilter.GaussianBlur(feather))
    return mask


def text_panel(orig, box):
    """Where the rules text box sits: a little wider than the art window."""
    w_img, h_img = orig.size
    x0, y0, x1, y1 = box[0], box[1], box[2], box[3]
    m = int(w_img * 0.012)
    px0, px1 = max(0, x0 - m), min(w_img, x1 + m)
    py0 = min(h_img - 40, y1 + int(w_img * 0.006))
    py1 = h_img - int(w_img * 0.028)
    return px0, py0, px1, py1   # left, top, right, bottom


def text_fix(card_index):
    return str(card_index) in [str(i) for i in TEXT_FIX.get("cards", [])]


def text_area(orig, box):
    """The rules text area inside the real text box, and the whole box."""
    px0, py0, px1, py1 = text_panel(orig, box)
    panel = orig.crop((px0, py0, px1, py1))
    pw, ph = panel.size
    left = int(pw * 0.055)
    top = rules_text.text_top(panel, left, pw - left)
    bottom = int(ph * 0.82)
    rect = (px0 + left, py0 + top, px1 - left, py0 + bottom)
    return (px0, py0, px1, py1), (top, bottom), rect


def draw_fixed_text(img, orig, box, card):
    """Set the card's own rules text again, with the display name in it."""
    (px0, py0, px1, py1), (top, bottom), rect = text_area(orig, box)
    s = card["scryfall"]
    body = s.get("oracle_text") or ""
    if not body and s.get("card_faces"):
        body = "\n".join(f.get("oracle_text") or "" for f in s["card_faces"])
    body = rules_text.substitute(body, s["name"], card["display_name"])
    flavor = TEXT_FIX.get("flavor", {}).get(str(card["index"])) or ""
    if flavor:
        syms = {x: mtg_symbols.ensure(x)
                for x in set(re.findall(r"\{[^}]+\}", body + flavor))}
        split = int((bottom - top) * 0.58)
        rules_text.draw_rules(img, (rect[0], rect[1], rect[2], py0 + top + split), body,
                              syms)
        rules_text.draw_rules(img, (rect[0], py0 + top + split, rect[2], rect[3]),
                              flavor, syms, italic=True)
        return
    syms = {x: mtg_symbols.ensure(x) for x in set(re.findall(r"\{[^}]+\}", body))}
    rules_text.draw_rules(img, rect, body, syms)


def saga_panel(orig, box):
    """The chapter panel of a Saga frame: its rect and the divider rows.

    A Saga keeps its rules in a narrow panel at the left, one box per chapter,
    each with a Roman numeral badge on the panel's edge. The badges and the
    dividers stay as printed; only the words inside the boxes change.
    """
    w, h = orig.size
    g = orig.convert("L").load()
    left = int(w * 0.125)
    right = box[0] - 4
    top = box[1] + 2
    bottom = box[3] + 2
    rows = []
    for y in range(top + 8, bottom - 8):
        vals = sorted(g[x, y] for x in range(left + 6, right - 4, 2))
        rows.append((y, vals[int(len(vals) * 0.9)]))
    hits, last = [], None
    for i in range(7, len(rows) - 7):
        y, v = rows[i]
        if v < rows[i - 7][1] - 8 and v < rows[i + 7][1] - 8:
            if last is None or y - last > 12:
                hits.append(y)
            last = y
    return (left, top, right, bottom), hits


def draw_saga_text(img, orig, box, card):
    """Set each chapter of a Saga again, with the display name on it."""
    (left, top, right, bottom), divs = saga_panel(orig, box)
    chapters = TEXT_FIX.get("saga", {}).get(str(card["index"]))
    if not chapters or len(divs) < len(chapters):
        return
    divs = divs[-len(chapters):]
    s = card["scryfall"]
    edges = list(divs) + [bottom]
    for text, by0, by1 in zip(chapters, edges[:-1], edges[1:]):
        body = rules_text.substitute(text, s["name"], card["display_name"])
        crop = img.crop((left - 4, by0 + 2, right, by1 - 2))
        img.paste(rules_text.clean_box(crop, 0, crop.size[1] - 1),
                  (left - 4, by0 + 2))
        syms = {x: mtg_symbols.ensure(x) for x in set(re.findall(r"\{[^}]+\}", body))}
        # the printed chapters are set a little smaller than the room allows
        rules_text.draw_rules(img, (left + 9, by0 + 6, right - 11, by1 - 5),
                              body, syms, max_size=30)


def full_art_card(orig, box, display_name, real_name, art, card_index=None,
                  mana_cost=None):
    """Picture over the whole card, real text box and mana symbols kept."""
    w_img, h_img = orig.size
    x0, y0, x1, y1, _ = box
    img = orig.copy()
    # the picture covers the whole card; the text box sits on top of it
    place_art(img, w_img, h_img, art, card_index)
    draw_title(img, orig, display_name, y0, full=True, mana_cost=mana_cost)
    px0, py0, px1, py1 = text_panel(orig, box)
    panel = orig.crop((px0, py0, px1, py1))
    if text_fix(card_index):
        _, (top, bottom), _ = text_area(orig, box)
        panel = rules_text.clean_box(panel, top, bottom)
    under = img.crop((px0, py0, px1, py1))
    # the picture shows a little through the box: lift it, then let the real box
    # cover most of it so the rules text stays easy to read
    under = Image.eval(under, lambda v: min(255, int(v * 0.55 + PANEL_LIFT)))
    blended = Image.blend(under, panel, PANEL_ALPHA)
    img.paste(blended, (px0, py0),
              rounded_mask((px1 - px0, py1 - py0), int(w_img * 0.020), 2))
    img.paste(orig.crop((0, py1, w_img, h_img)), (0, py1))
    draw_identity(img, (x0, y0, x1, py0 - int(w_img * 0.004)), real_name)
    return img


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--only")
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--default", type=int, default=None,
                    help="picture number to use for cards without a pick")
    ap.add_argument("--out", default=OUT)
    ap.add_argument("--style", default="auto", choices=("auto", "window", "full"),
                    help="auto: use data/styles.json, else full art")
    args = ap.parse_args()

    styles_path = os.path.join(ROOT, "data", "styles.json")
    styles = json.load(open(styles_path)) if os.path.exists(styles_path) else {}
    framing_path = os.path.join(ROOT, "data", "framing.json")
    global FRAMING, TEXT_FIX, FOOTER
    FRAMING = json.load(open(framing_path)) if os.path.exists(framing_path) else {}
    fix_path = os.path.join(ROOT, "data", "text_fix.json")
    if os.path.exists(fix_path):
        TEXT_FIX = json.load(open(fix_path))
    footer_path = os.path.join(ROOT, "data", "footer.json")
    if os.path.exists(footer_path):
        FOOTER = json.load(open(footer_path))

    cards = json.load(open(DATA))["cards"]
    if args.only:
        wanted = {int(x) for x in args.only.split(",") if x.strip()}
        cards = [c for c in cards if c["index"] in wanted]
    elif not args.all:
        ap.error("give --only N,N or --all")

    picks = json.load(open(PICKS)) if os.path.exists(PICKS) else {}
    if args.default is not None:
        for card in cards:
            picks.setdefault(str(card["index"]), args.default)
    out_dir = args.out
    os.makedirs(out_dir, exist_ok=True)

    made, failed = 0, []
    report = {}
    global STYLES
    STYLES = styles
    for card in cards:
        img, msg, foot = build(card, picks, args.style)
        if img is None:
            failed.append((card["index"], card["display_name"], msg))
            print("%3d  FAIL  %-26s %s" % (card["index"], card["display_name"], msg))
            continue
        out = os.path.join(out_dir, "%03d.png" % card["index"])
        img.save(out, dpi=(300, 300))
        report[str(card["index"])] = {"foot": foot, "size": list(img.size)}
        made += 1
        print("%3d  ok    %-26s %s" % (card["index"], card["display_name"], msg))

    keep = {}
    rpath = os.path.join(out_dir, "report.json")
    if os.path.exists(rpath):          # --only keeps the rest of the last build
        try:
            keep = json.load(open(rpath))
        except ValueError:
            keep = {}
    keep.update(report)
    with open(rpath, "w") as f:
        json.dump(keep, f, indent=1, sort_keys=True)

    print("\n%d cards -> %s" % (made, out_dir))
    if failed:
        print("failed:", [(n, m) for n, _, m in failed])
    return 0


if __name__ == "__main__":
    sys.exit(main())
