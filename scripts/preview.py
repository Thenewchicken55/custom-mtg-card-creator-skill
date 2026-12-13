#!/usr/bin/env python3
"""Build PNG contact sheets so the deck can be checked 12 cards at a time.

Usage:
  python scripts/preview.py            # contact sheets + print-sheet previews
  python scripts/preview.py --cards    # contact sheets only
"""
import argparse
import glob
import json
import os
import sys

import pypdfium2 as pdfium
from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
OUT = os.path.join(ROOT, "out", "preview")
DATA = os.path.join(ROOT, "data", "cards.json")

COLS, ROWS = 4, 3
CARD_PX = 300


def render_pdf(path, width_px, page=0):
    pdf = pdfium.PdfDocument(path)
    page = pdf[page]
    w_pt, _ = page.get_size()
    scale = (width_px / w_pt) * 72 / 72
    return page.render(scale=scale).to_pil().convert("RGB")


def contact_sheets(cards):
    os.makedirs(OUT, exist_ok=True)
    per = COLS * ROWS
    paths = []
    for start in range(0, len(cards), per):
        chunk = cards[start:start + per]
        num = start // per + 1
        imgs = []
        for card in chunk:
            pdf = os.path.join(ROOT, "out", "cards",
                               glob.glob1(os.path.join(ROOT, "out", "cards"),
                                          "%03d-*.pdf" % card["index"])[0])
            imgs.append((card, render_pdf(pdf, CARD_PX)))
        cw, ch = imgs[0][1].size
        cap = 18
        gap = 12
        sheet = Image.new("RGB", (COLS * cw + (COLS + 1) * gap,
                                  ROWS * (ch + cap) + (ROWS + 1) * gap), (250, 249, 246))
        draw = ImageDraw.Draw(sheet)
        try:
            font = ImageFont.truetype("/System/Library/Fonts/Helvetica.ttc", 12)
        except Exception:
            font = ImageFont.load_default()
        for i, (card, img) in enumerate(imgs):
            col, row = i % COLS, i // COLS
            x = gap + col * (cw + gap)
            y = gap + row * (ch + cap + gap)
            sheet.paste(img, (x, y))
            draw.text((x + 2, y + ch + 3),
                      "%03d  %s" % (card["index"], card["display_name"]),
                      fill=(40, 38, 34), font=font)
        path = os.path.join(OUT, "contact-%02d.png" % num)
        sheet.save(path)
        paths.append(path)
        print("wrote", os.path.relpath(path, ROOT), sheet.size)
    return paths


def sheet_previews():
    os.makedirs(OUT, exist_ok=True)
    for pdf in sorted(glob.glob(os.path.join(ROOT, "out", "print", "*.pdf"))):
        img = render_pdf(pdf, 900)
        path = os.path.join(OUT, os.path.basename(pdf).replace(".pdf", ".png"))
        img.save(path)
        print("wrote", os.path.relpath(path, ROOT), img.size)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--cards", action="store_true")
    args = ap.parse_args()
    with open(DATA) as f:
        cards = sorted(json.load(f)["cards"], key=lambda c: c["index"])
    contact_sheets(cards)
    if not args.cards:
        sheet_previews()
    return 0


if __name__ == "__main__":
    sys.exit(main())
