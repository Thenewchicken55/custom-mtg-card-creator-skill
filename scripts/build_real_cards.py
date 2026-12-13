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
import os
import statistics
import sys
import urllib.request

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont, ImageStat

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


def draw_source(card_img, card):
    """Bottom line of the card: where the picture comes from."""
    w_img, h_img = card_img.size
    s = card["scryfall"]
    rarity = {"mythic": "M", "rare": "R", "uncommon": "U", "common": "C"}.get(
        s.get("rarity", ""), "C")
    text = "%s \u2014 %s" % (card["franchise"].upper(), card["character"])

    y0, y1 = int(h_img * 0.915), int(h_img * 0.975)
    x0, x1 = int(w_img * 0.020), int(w_img * 0.600)
    fill = stretch_fill(card_img, x0, y0, x1, y1, feather=1)
    bg = fill.getpixel((fill.size[0] // 2, fill.size[1] // 2))

    draw = ImageDraw.Draw(card_img)
    path = os.path.join(FONTS, "gotham-medium.ttf")
    lines = ["", text]
    lines[0] = "%s %s  \u00b7  %s \u00b7 EN" % (s.get("collector_number", ""), rarity,
                                           s.get("set", "").upper())
    lines[1] = "%s \u2014 %s" % (card["franchise"].upper(), card["character"])
    avail = (x1 - x0) - 8
    centres = [y0 + (y1 - y0) // 3, y0 + 2 * (y1 - y0) // 3]
    for i, line in enumerate(lines):
        size = int(h_img * (0.0150 if i else 0.0132))
        while size > 7:
            f = ImageFont.truetype(path, size)
            if draw.textbbox((0, 0), line, font=f)[2] <= avail:
                break
            size -= 1
        f = ImageFont.truetype(path, size)
        tb = draw.textbbox((0, 0), line, font=f)
        ty = centres[i] - (tb[3] - tb[1]) // 2 - tb[1]
        draw.text((x0 + 4, ty), line, font=f, fill=text_on(bg))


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


def bar_ink_scan(orig, x0, x1, y0, y1, fill):
    """Find where the old card name ends and where the mana box starts."""
    h = y1 - y0
    fp = fill.load()
    ref = [fp[0, yy] for yy in range(h)]
    prof = orig.crop((x0, y0, orig.size[0], y1)).load()

    def dev(x):
        if x < x0 or x >= orig.size[0]:
            return 0.0
        tot = 0
        for yy in range(0, h, 3):
            p = prof[x, yy]
            r = ref[yy]
            tot += abs(p[0] - r[0]) + abs(p[1] - r[1]) + abs(p[2] - r[2])
        return tot / float(3 * len(range(0, h, 3)))

    step = 2
    xs = list(range(x0, x1, step))
    ink = [dev(x) > 12 for x in xs]
    if not any(ink):
        return x0, None

    # the widest empty stretch on the bar separates the name from the mana box
    best_len, best_i = 0, None
    run = 0
    for i, has in enumerate(ink):
        if has:
            run = 0
        else:
            run += 1
            if run > best_len:
                best_len, best_i = run, i - run + 1
    if best_len * step < 24 or best_i is None:
        last = max(i for i, has in enumerate(ink) if has)
        return xs[last], None

    before = [i for i in range(best_i) if ink[i]]
    after = [i for i in range(best_i + best_len, len(ink)) if ink[i]]
    title_end = xs[before[-1]] if before else x0
    box_x = xs[after[0]] - 6 if after else None
    return title_end, box_x


def draw_title(card_img, orig, display_name, art_top, full=False):
    """Cover the old card name and write the new one in Beleren Bold."""
    w_img, h_img = card_img.size
    fx0 = int(w_img * 0.015)
    y0, y1 = int(w_img * 0.056), art_top - 2
    if y1 - y0 < 24:
        y0, y1 = art_top - 30, art_top - 2
    x0 = int(w_img * 0.07)
    bg = band_colour(orig, y0, y1, x0, int(w_img * 0.70))

    # one clean column of the real bar carries its gradient, without the old name
    col = row_medians(orig, int(w_img * 0.56), y0, int(w_img * 0.73), y1)
    fill = col.resize((w_img - fx0, y1 - y0), Image.LANCZOS)
    if max(ImageStat.Stat(fill).stddev) > 3:
        fill = fill.filter(ImageFilter.GaussianBlur(1.0))
    card_img.paste(fill, (fx0, y0))

    # the real bar edges, corners and mana box come back untouched
    px0 = int(w_img * 0.745)
    edge = orig.crop((px0, y0, w_img, y1))
    mask = Image.new("L", edge.size, 255)
    fade = Image.new("L", edge.size, 0)
    ImageDraw.Draw(fade).rectangle([8, 0, edge.size[0], edge.size[1]], fill=255)
    mask = Image.composite(mask, fade, fade).filter(ImageFilter.GaussianBlur(4))
    card_img.paste(edge, (px0, y0), mask)
    card_img.paste(orig.crop((0, max(0, y0 - 3), w_img, y0)), (0, max(0, y0 - 3)))
    card_img.paste(orig.crop((0, y1, w_img, min(h_img, y1 + 3))), (0, y1))

    x1 = px0 - 4
    draw = ImageDraw.Draw(card_img)
    avail = (x1 - x0) - 18
    size = int(w_img * 0.052)
    while size > 15:
        f = font(size)
        if draw.textbbox((0, 0), display_name, font=f)[2] <= avail:
            break
        size -= 1
    f = font(size)
    tb = draw.textbbox((0, 0), display_name, font=f)
    ty = y0 + ((y1 - y0) - (tb[3] - tb[1])) // 2 - tb[1] - int(w_img * 0.002)
    draw.text((x0 + 10, ty), display_name, font=f, fill=text_on(bg))


def draw_identity(card_img, box, real_name):
    """Small strip inside the art: the real card name stays readable."""
    x0, y0, x1, y1 = box
    card_w = card_img.size[0]
    strip_h = max(20, int(card_w * 0.042))
    pad = max(6, int(card_w * 0.010))
    overlay = Image.new("RGBA", card_img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(overlay)
    text = "based on %s" % real_name
    size = max(14, int(strip_h * 0.66))
    room = x1 - x0 - 2 * pad
    while size > 9:
        f = ImageFont.truetype(os.path.join(FONTS, "mplantin-i.ttf"), size)
        if d.textbbox((0, 0), text, font=f)[2] <= room - 2 * pad:
            break
        size -= 1
    tw = d.textbbox((0, 0), text, font=f)[2]
    sw, sh = min(tw + 2 * pad, room), strip_h
    sx, sy = x0 + pad, y1 - sh - pad
    d.rounded_rectangle([sx, sy, sx + sw, sy + sh], radius=max(3, sh // 3),
                        fill=(12, 11, 10, 165))
    d.text((sx + pad, sy + (sh - size) // 2 - 2), text, font=f, fill=(246, 243, 235, 240))
    card_img.paste(Image.alpha_composite(card_img.convert("RGBA"), overlay).convert("RGB"),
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
        return None, "no official image"
    orig = Image.open(png).convert("RGB")
    crop = art_crop(card)
    if crop is None:
        return None, "no art crop"

    box = find_art_window(orig, crop)
    if box is None:
        return None, "art window not found"
    x0, y0, x1, y1, diff = box

    variant = picks.get(str(card["index"]), 1)
    art_path = os.path.join(VAR_DIR, "%03d" % card["index"], "%02d.jpg" % variant)
    if not os.path.exists(art_path):
        return None, "no picture picked"
    art = Image.open(art_path).convert("RGB")

    if style == "auto":
        style = choose_style(card, art, box, orig.size[1], STYLES)
    if style == "full":
        img = full_art_card(orig, box, card["display_name"], card["scryfall"]["name"], art,
                            card["index"])
    else:
        img = orig.copy()
        fill_art(img, (x0, y0, x1, y1), art, card["index"])
        draw_title(img, orig, card["display_name"], y0)
        draw_identity(img, (x0, y0, x1, y1), card["scryfall"]["name"])
    draw_source(img, card)
    return img, "ok (match %.1f)" % diff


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


def full_art_card(orig, box, display_name, real_name, art, card_index=None):
    """Picture over the whole card, real text box and mana symbols kept."""
    w_img, h_img = orig.size
    x0, y0, x1, y1, _ = box
    img = orig.copy()
    # the picture covers the whole card; the text box sits on top of it
    place_art(img, w_img, h_img, art, card_index)
    draw_title(img, orig, display_name, y0, full=True)
    px0, py0, px1, py1 = text_panel(orig, box)
    panel = orig.crop((px0, py0, px1, py1))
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
    global FRAMING
    FRAMING = json.load(open(framing_path)) if os.path.exists(framing_path) else {}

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
    global STYLES
    STYLES = styles
    for card in cards:
        img, msg = build(card, picks, args.style)
        if img is None:
            failed.append((card["index"], card["display_name"], msg))
            print("%3d  FAIL  %-26s %s" % (card["index"], card["display_name"], msg))
            continue
        out = os.path.join(out_dir, "%03d.png" % card["index"])
        img.save(out, dpi=(300, 300))
        made += 1
        print("%3d  ok    %-26s %s" % (card["index"], card["display_name"], msg))

    print("\n%d cards -> %s" % (made, out_dir))
    if failed:
        print("failed:", [(n, m) for n, _, m in failed])
    return 0


if __name__ == "__main__":
    sys.exit(main())
