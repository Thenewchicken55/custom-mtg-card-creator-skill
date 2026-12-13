#!/usr/bin/env python3
"""Lay the 100 card fronts out 9-up on US Letter sheets, ready to print.

Each cell is 67 x 92 mm (63 x 88 mm trim + 2 mm bleed on every edge), so a
3 x 3 grid is 201 x 276 mm: it fits US Letter (215.9 x 279.4 mm) with the
bleed intact. Print at 100% and cut on the grey lines.

Usage:
  python scripts/impose.py                 # all 100 cards, 12 sheets
  python scripts/impose.py --only 1,2,38   # one sheet with a subset
"""
import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from reportlab.lib.colors import Color, HexColor
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas as pdfcanvas

from render_cards import CELL_H, CELL_W, TRIM_H, TRIM_W, draw_card, load_cards, BLEED

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
OUT_SHEETS = os.path.join(ROOT, "out", "print")

LETTER = (215.9, 279.4)
COLS, ROWS = 3, 3
PER_SHEET = COLS * ROWS

GRID_W, GRID_H = COLS * CELL_W, ROWS * CELL_H
MX = (LETTER[0] - GRID_W) / 2.0
MY = (LETTER[1] - GRID_H) / 2.0

CUT = Color(0.55, 0.55, 0.55)


def draw_marks(c, ox, oy, col, row):
    """Trim outline + corner ticks, drawn outside the trim box where space allows."""
    tx = ox + BLEED
    ty = oy + BLEED
    c.setStrokeColor(CUT)
    c.setLineWidth(0.25)
    c.setDash(2, 2)
    c.rect(tx * mm, ty * mm, TRIM_W * mm, TRIM_H * mm, stroke=1, fill=0)
    c.setDash()

    c.setLineWidth(0.4)
    t = 3.2
    corners = [(tx, ty, 1, -1), (tx + TRIM_W, ty, -1, -1),
               (tx, ty + TRIM_H, 1, 1), (tx + TRIM_W, ty + TRIM_H, -1, 1)]
    for cx, cy, dx, dy in corners:
        # only outside the grid, so marks never land on a neighbour card
        if dx < 0 and col == COLS - 1:
            continue
        if dx > 0 and col == 0:
            continue
        if dy < 0 and row == ROWS - 1:
            continue
        if dy > 0 and row == 0:
            continue
        c.line(cx * mm, cy * mm, (cx + dx * t) * mm, cy * mm)
        c.line(cx * mm, cy * mm, cx * mm, (cy + dy * t) * mm)


def build_sheets(cards, outdir):
    os.makedirs(outdir, exist_ok=True)
    sheets = []
    total = len(cards)
    for start in range(0, total, PER_SHEET):
        chunk = cards[start:start + PER_SHEET]
        num = start // PER_SHEET + 1
        path = os.path.join(outdir, "sheet-%02d.pdf" % num)
        c = pdfcanvas.Canvas(path, pagesize=(LETTER[0] * mm, LETTER[1] * mm))
        c.setTitle("Kenrith crossover proxies - sheet %02d" % num)

        for slot, card in enumerate(chunk):
            col, row = slot % COLS, slot // COLS
            ox = MX + col * CELL_W
            oy = LETTER[1] - MY - (row + 1) * CELL_H
            draw_card(c, card, ox, oy)
            draw_marks(c, ox, oy, col, row)

        # print instruction in the left margin, rotated
        c.saveState()
        c.setFillColor(Color(0.35, 0.35, 0.35))
        c.setFont("Helvetica", 5.5)
        c.translate(MX / 2.0 * mm, 60 * mm)
        c.rotate(90)
        c.drawString(0, 0, "Kenrith crossover proxies - sheet %02d/%02d - "
                           "print at 100%% (no scaling), cut on grey lines - "
                           "card 63 x 88 mm" % (num, (total + PER_SHEET - 1) // PER_SHEET))
        c.restoreState()

        # card numbers on the sheet edge, easy to check after cutting
        c.setFont("Helvetica", 4.5)
        c.setFillColor(Color(0.45, 0.45, 0.45))
        c.drawString(MX / 2.0 * mm, (LETTER[1] - MY + 1.0) * mm,
                     "cards %03d-%03d" % (chunk[0]["index"], chunk[-1]["index"]))
        c.showPage()
        c.save()
        sheets.append((path, len(chunk)))
        print("wrote %s (%d cards)" % (os.path.relpath(path, ROOT), len(chunk)))
    return sheets


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", help="comma separated card numbers")
    ap.add_argument("--out", default=OUT_SHEETS)
    args = ap.parse_args()

    cards = load_cards()
    if args.only:
        wanted = {int(x) for x in args.only.split(",") if x.strip()}
        cards = [c for c in cards if c["index"] in wanted]
    cards.sort(key=lambda c: c["index"])

    sheets = build_sheets(cards, args.out)
    print("%d sheet(s), %d cards, %d per sheet, 201 x 276 mm grid on US Letter"
          % (len(sheets), len(cards), PER_SHEET))
    missing = [c["index"] for c in cards
               if not os.path.exists(os.path.join(ROOT, c.get("art_file") or ""))]
    if missing:
        print("cards still without art: %d (%s...)" % (len(missing), missing[:8]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
