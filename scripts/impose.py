#!/usr/bin/env python3
"""Lay the finished card fronts out 9-up on Letter and A4, ready to print.

Each card is placed at its real trim size, 63.5 x 88.9 mm (2.5 x 3.5 in),
with 0.5 mm of edge-extended bleed. A 3 x 3 grid is 193.5 x 269.7 mm, which
fits both US Letter (215.9 x 279.4 mm) and A4 (210 x 297 mm) with a printable
margin all round. Print at 100% / actual size, never "fit to page", and cut
on the dashed trim lines.

The cards come from out/cards_real (the finished PNGs), not from the old
synthetic renderer, so the sheet is exactly what the review page shows.

Usage:
  python scripts/impose.py                    # all 100 cards, Letter and A4
  python scripts/impose.py --paper letter     # one paper size
  python scripts/impose.py --only 1,2,38      # one sheet with a subset
"""
import argparse
import json
import os
import sys

from PIL import Image
from reportlab.lib.colors import Color
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas as pdfcanvas

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DATA = os.path.join(ROOT, "data", "cards.json")
CARD_DIR = os.path.join(ROOT, "out", "cards_real")
OUT = os.path.join(ROOT, "out", "print")

# Real Magic card trim, and the standard small bleed used here. A 3 mm bleed
# does not fit 3 x 3 on Letter; 0.5 mm leaves a safe margin on both papers.
TRIM_W, TRIM_H = 63.5, 88.9
BLEED = 0.5
CELL_W, CELL_H = TRIM_W + 2 * BLEED, TRIM_H + 2 * BLEED
COLS, ROWS = 3, 3
PER_SHEET = COLS * ROWS

PAPERS = {
    "letter": (215.9, 279.4, "US Letter"),
    "a4": (210.0, 297.0, "A4"),
}

CUT = Color(0.42, 0.42, 0.42)
NOTE = Color(0.35, 0.35, 0.35)


def load_cards():
    with open(DATA) as f:
        return json.load(f)["cards"]


def card_path(n):
    return os.path.join(CARD_DIR, "%03d.png" % n)


def bleed_image(path, bleed_px=6):
    """Pad the finished card with its own edge pixels.

    The built cards are exactly the trim size, with no bleed. Repeating the
    outer row/column outward gives the cutter a little room without showing
    a white sliver if the blade wanders by half a millimetre.
    """
    im = Image.open(path).convert("RGB")
    w, h = im.size
    b = bleed_px
    out = Image.new("RGB", (w + 2 * b, h + 2 * b))
    out.paste(im, (b, b))
    top = im.crop((0, 0, w, 1)).resize((w, b), Image.NEAREST)
    bottom = im.crop((0, h - 1, w, h)).resize((w, b), Image.NEAREST)
    left = im.crop((0, 0, 1, h)).resize((b, h), Image.NEAREST)
    right = im.crop((w - 1, 0, w, h)).resize((b, h), Image.NEAREST)
    out.paste(top, (b, 0))
    out.paste(bottom, (b, h + b))
    out.paste(left, (0, b))
    out.paste(right, (w + b, b))
    for x, y in ((0, 0), (w + b, 0), (0, h + b), (w + b, h + b)):
        colour = out.getpixel((b if x == 0 else w + b - 1,
                               b if y == 0 else h + b - 1))
        out.paste(Image.new("RGB", (b, b), colour), (x, y))
    return out


def draw_trim(c, tx, ty):
    """Dashed trim outline, drawn on the cut line itself.

    The line is hairline so it disappears when the card is cut; it is only a
    guide while the sheet is whole.
    """
    c.setStrokeColor(CUT)
    c.setLineWidth(0.25)
    c.setDash(2.2, 1.6)
    c.rect(tx * mm, ty * mm, TRIM_W * mm, TRIM_H * mm, stroke=1, fill=0)
    c.setDash()


def draw_card(c, card, ox, oy):
    """Place one card at ox/oy, the bottom-left of its bleed box, in mm."""
    n = card["index"]
    path = card_path(n)
    if not os.path.exists(path):
        raise FileNotFoundError("%s is missing; build it before imposing" % path)
    im = bleed_image(path)
    c.drawImage(ImageReader(im), ox * mm, oy * mm,
                width=CELL_W * mm, height=CELL_H * mm,
                preserveAspectRatio=False, mask=None)
    draw_trim(c, ox + BLEED, oy + BLEED)


def card_span(chunk):
    first, last = chunk[0]["index"], chunk[-1]["index"]
    return "card %03d" % first if first == last else "cards %03d-%03d" % (first, last)


def sheet_label(c, paper, num, total, chunk):
    """Vertical note in the left margin, clear of the non-printable edge."""
    w, h, _ = paper
    mx = (w - COLS * CELL_W) / 2.0
    c.saveState()
    c.setFillColor(NOTE)
    c.setFont("Helvetica", 5.2)
    x = max(5.6, mx / 2.0)
    c.translate(x * mm, (h / 2.0) * mm)
    c.rotate(90)
    c.drawCentredString(0, 0,
                        "sheet %02d/%02d  -  %s  -  "
                        "print at 100%% (actual size)  -  "
                        "card %.1f x %.1f mm" % (
                            num, total, card_span(chunk), TRIM_W, TRIM_H))
    c.restoreState()


def render_page(c, chunk, paper, num, total):
    w, h, _ = paper
    grid_w, grid_h = COLS * CELL_W, ROWS * CELL_H
    mx = (w - grid_w) / 2.0
    my = (h - grid_h) / 2.0
    for slot, card in enumerate(chunk):
        col, row = slot % COLS, slot // COLS
        ox = mx + col * CELL_W
        oy = h - my - (row + 1) * CELL_H
        draw_card(c, card, ox, oy)
    sheet_label(c, paper, num, total, chunk)


def build_sheets(cards, paper_name, outdir):
    w, h, label = PAPERS[paper_name]
    total = (len(cards) + PER_SHEET - 1) // PER_SHEET
    folder = os.path.join(outdir, paper_name)
    os.makedirs(folder, exist_ok=True)

    made = []
    for start in range(0, len(cards), PER_SHEET):
        chunk = cards[start:start + PER_SHEET]
        num = start // PER_SHEET + 1
        path = os.path.join(folder, "sheet-%02d.pdf" % num)
        c = pdfcanvas.Canvas(path, pagesize=(w * mm, h * mm), pageCompression=1)
        c.setTitle("Kenrith crossover proxies - %s - sheet %02d" % (label, num))
        c.setAuthor("Kenrith proxy deck")
        render_page(c, chunk, (w, h, label), num, total)
        c.showPage()
        c.save()
        made.append(path)
        print("wrote %s (%d cards)" % (os.path.relpath(path, ROOT), len(chunk)))

    combined = os.path.join(outdir, "deck-%s.pdf" % paper_name)
    c = pdfcanvas.Canvas(combined, pagesize=(w * mm, h * mm), pageCompression=1)
    c.setTitle("Kenrith crossover proxies - %s - all %d sheets" % (label, total))
    c.setAuthor("Kenrith proxy deck")
    for start in range(0, len(cards), PER_SHEET):
        chunk = cards[start:start + PER_SHEET]
        num = start // PER_SHEET + 1
        key = "sheet-%02d" % num
        c.bookmarkPage(key)
        c.addOutlineEntry("Sheet %02d (%s)" % (num, card_span(chunk)),
                          key, level=0)
        render_page(c, chunk, (w, h, label), num, total)
        c.showPage()
    c.save()
    print("wrote %s (%d sheets)" % (os.path.relpath(combined, ROOT), total))
    return made, combined


def write_note(outdir, cards, papers):
    total = (len(cards) + PER_SHEET - 1) // PER_SHEET
    lines = [
        "Kenrith crossover proxy deck - print files",
        "",
        "%d cards, %d per sheet (%d columns x %d rows), %d sheets."
        % (len(cards), PER_SHEET, COLS, ROWS, total),
        "Card trim: %.1f x %.1f mm (%.2f x %.2f in), real Magic card size."
        % (TRIM_W, TRIM_H, TRIM_W / 25.4, TRIM_H / 25.4),
        "Bleed: %.1f mm of edge-extended picture on every side." % BLEED,
        "",
        "PRINT AT 100% / ACTUAL SIZE. Never choose \"fit to page\" or",
        "\"shrink oversized pages\": that is what makes the cards too small.",
        "",
        "Cut on the dashed lines. A ruler and a sharp craft knife give the",
        "straightest edge; a guillotine is faster. The corners are square in",
        "the PDF, so use a 3.5 mm (1/8 in) corner rounder if you want the",
        "rounded Magic corners.",
        "",
        "Files:",
    ]
    for paper in papers:
        _, _, label = PAPERS[paper]
        lines.append(("  deck-%s.pdf" % paper).ljust(24)
                     + "all %d sheets, %s" % (total, label))
        lines.append(("  %s/sheet-NN.pdf" % paper).ljust(24)
                     + "one sheet per file, %s" % label)
    lines += [
        "",
        "Sheet 1 starts at card 001; the last sheet holds the remaining card(s).",
        "The same deck is provided on both papers: print the one your printer",
        "is loaded with. A4 has more room at the edge; Letter is the tighter fit.",
        "",
    ]
    path = os.path.join(outdir, "README.txt")
    with open(path, "w") as f:
        f.write("\n".join(lines))
    print("wrote %s" % os.path.relpath(path, ROOT))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", help="comma separated card numbers")
    ap.add_argument("--paper", choices=("letter", "a4", "both"), default="both")
    ap.add_argument("--out", default=OUT)
    args = ap.parse_args()

    cards = load_cards()
    missing = [c["index"] for c in cards if not os.path.exists(card_path(c["index"]))]
    if args.only:
        wanted = {int(x) for x in args.only.split(",") if x.strip()}
        cards = [c for c in cards if c["index"] in wanted]
        missing = [n for n in missing if n in wanted]
    cards.sort(key=lambda c: c["index"])
    if not cards:
        ap.error("no matching cards")
    if missing:
        print("missing built cards: %s" % missing[:12])
        return 2

    papers = ("letter", "a4") if args.paper == "both" else (args.paper,)
    for paper in papers:
        build_sheets(cards, paper, args.out)
    write_note(args.out, cards, papers)

    grid_w, grid_h = COLS * CELL_W, ROWS * CELL_H
    print("%d cards, %d per sheet, %.1f x %.1f mm card, %.1f x %.1f mm grid"
          % (len(cards), PER_SHEET, TRIM_W, TRIM_H, grid_w, grid_h))
    return 0


if __name__ == "__main__":
    sys.exit(main())
