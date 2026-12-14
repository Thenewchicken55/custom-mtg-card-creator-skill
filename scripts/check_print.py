#!/usr/bin/env python3
"""Check the print sheets: right paper, right count, right card size.

  python scripts/check_print.py [--out out/print] [--paper both]

For each combined deck PDF it checks:
  * the page size is really US Letter or A4
  * there is one page per nine cards
  * every page has the expected number of placed cards
  * every card occupies exactly 63.5 x 88.9 mm of trim (64.5 x 89.9 mm with
    the 0.5 mm bleed), so nothing was scaled to fit
  * the grid keeps at least 4 mm to the paper edge
  * each placed picture is the right card, by matching it against
    out/cards_real (catches an order or page-assembly error)

Exit code 0 when every check passes, 1 when one fails.
"""
import argparse
import json
import math
import os
import sys

import pypdfium2 as pdfium
from PIL import Image, ImageChops, ImageStat

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
CARD_DIR = os.path.join(ROOT, "out", "cards_real")
DATA = os.path.join(ROOT, "data", "cards.json")

TRIM_W, TRIM_H = 63.5, 88.9
BLEED = 0.5
CELL_W, CELL_H = TRIM_W + 2 * BLEED, TRIM_H + 2 * BLEED
PER_SHEET = 9
PAPERS = {
    "letter": (215.9, 279.4, "US Letter"),
    "a4": (210.0, 297.0, "A4"),
}


def load_cards():
    with open(DATA) as f:
        return sorted(json.load(f)["cards"], key=lambda c: c["index"])


def mm(points):
    return points * 25.4 / 72.0


def diff(a, b):
    return sum(ImageStat.Stat(ImageChops.difference(a, b)).mean) / 3.0


def fingerprints(cards):
    """Tiny pictures of every built card, enough to tell one card from another."""
    fp = {}
    for card in cards:
        path = os.path.join(CARD_DIR, "%03d.png" % card["index"])
        if not os.path.exists(path):
            raise FileNotFoundError(path)
        fp[card["index"]] = Image.open(path).convert("RGB").resize(
            (24, 34), Image.LANCZOS)
    return fp


def check_paper(paper, outdir, cards, fp):
    w_mm, h_mm, label = PAPERS[paper]
    path = os.path.join(outdir, "deck-%s.pdf" % paper)
    bad = []
    if not os.path.exists(path):
        return ["%s: missing" % path]
    doc = pdfium.PdfDocument(path)
    pages = math.ceil(len(cards) / PER_SHEET)
    if len(doc) != pages:
        bad.append("%s: %d pages, expected %d" % (label, len(doc), pages))

    for num, page in enumerate(doc, 1):
        pw, ph = mm(page.get_width()), mm(page.get_height())
        if abs(pw - w_mm) > 0.05 or abs(ph - h_mm) > 0.05:
            bad.append("%s sheet %02d: page is %.2f x %.2f mm, expected %.1f x %.1f"
                       % (label, num, pw, ph, w_mm, h_mm))
        chunk = cards[(num - 1) * PER_SHEET:num * PER_SHEET]
        objs = [o for o in page.get_objects() if o.type == 3]
        if len(objs) != len(chunk):
            bad.append("%s sheet %02d: %d cards placed, expected %d"
                       % (label, num, len(objs), len(chunk)))
            continue

        # row-major order: top row first, then left to right
        objs.sort(key=lambda o: (-o.get_bounds()[3], o.get_bounds()[0]))
        scale = 100 / 72.0
        rendered = page.render(scale=scale).to_pil().convert("RGB")
        page_h = page.get_height()

        for obj, card in zip(objs, chunk):
            x0, y0, x1, y1 = obj.get_bounds()
            cell_w, cell_h = mm(x1 - x0), mm(y1 - y0)
            if abs(cell_w - CELL_W) > 0.05 or abs(cell_h - CELL_H) > 0.05:
                bad.append("%s sheet %02d card %03d: trim is %.2f x %.2f mm, "
                           "expected %.1f x %.1f"
                           % (label, num, card["index"], cell_w - 2 * BLEED,
                              cell_h - 2 * BLEED, TRIM_W, TRIM_H))
            margin = min(mm(x0), mm(y0), mm(page.get_width() - x1),
                         mm(page_h - y1))
            if margin < 4.0:
                bad.append("%s sheet %02d card %03d: only %.2f mm to the paper edge"
                           % (label, num, card["index"], margin))

            bleed = BLEED * 72 / 25.4
            crop = rendered.crop((
                round((x0 + bleed) * scale),
                round((page_h - y1 + bleed) * scale),
                round((x1 - bleed) * scale),
                round((page_h - y0 - bleed) * scale),
            )).resize((24, 34), Image.LANCZOS)
            best = min((diff(crop, pic), n) for n, pic in fp.items())
            if best[1] != card["index"]:
                bad.append("%s sheet %02d slot %d: expected card %03d, found %03d"
                           % (label, num, chunk.index(card) + 1,
                              card["index"], best[1]))
    return bad


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=os.path.join(ROOT, "out", "print"))
    ap.add_argument("--paper", choices=("letter", "a4", "both"), default="both")
    args = ap.parse_args()

    cards = load_cards()
    fp = fingerprints(cards)
    papers = ("letter", "a4") if args.paper == "both" else (args.paper,)
    failed = 0
    for paper in papers:
        bad = check_paper(paper, args.out, cards, fp)
        w_mm, h_mm, label = PAPERS[paper]
        if bad:
            failed += len(bad)
            print("\n%s: %d problem(s)" % (label, len(bad)))
            for line in bad[:20]:
                print("  " + line)
        else:
            print("%s: %d pages, %d cards, %.1f x %.1f mm trim - all pass"
                  % (label, math.ceil(len(cards) / PER_SHEET), len(cards),
                     TRIM_W, TRIM_H))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
