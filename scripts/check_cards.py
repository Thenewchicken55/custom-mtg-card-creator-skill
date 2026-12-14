#!/usr/bin/env python3
"""Check the built cards: the things that went wrong before.

  python scripts/check_cards.py [--out out/cards_real]

Every card is tested and the run fails if one test fails:
  * the picture exists, at 745 (or 744) x 1040, 300 dpi
  * the power/toughness box is exactly as printed (never washed over)
  * the source line sits inside the foot strip: whole words, nothing on the
    frame, nothing cut at the card's edge
  * no printed flavour line names the original card or its characters

Exit code 0 when every card passes, 1 when one fails.
"""
import argparse
import glob
import json
import os
import sys

from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_real_cards as B   # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)


def load(path):
    with open(path) as f:
        return json.load(f)


def printing(card):
    raw = glob.glob(os.path.join(ROOT, "data", "scryfall_cache", "%03d_*.json" % card["index"]))
    return load(raw[0]) if raw else {}


def strip_median(img, top):
    g = img.convert("L").load()
    w, h = img.size
    band = [g[x, y] for x in range(int(w * 0.30), int(w * 0.70), 3)
            for y in range(top, h - 2, 3)]
    return sorted(band)[len(band) // 2]


def check_power(out_path, orig, card):
    """The power/toughness box must be exactly as printed."""
    s = card["scryfall"]
    if not (s.get("power") and s.get("toughness")):
        return True, ""
    box = B.pt_box(orig, card)
    if not box:
        return False, "power/toughness box not found on the printed card"
    a = orig.crop(box)
    b = Image.open(out_path).convert("RGB").crop(box)
    diff = max(max(abs(p[c] - q[c]) for c in range(3))
               for p, q in zip(a.getdata(), b.getdata()))
    if diff > 6:
        return False, "power/toughness box changed (max diff %d)" % diff
    return True, ""


def check_foot(out_path, orig, card, foot):
    """The source line must sit fully inside the strip."""
    if not foot:
        return False, "no source line was set"
    img = Image.open(out_path).convert("RGB")
    w, h = img.size
    top = max(int(h * 0.86), min(B.bottom_band(orig), int(h * 0.955)))
    tops, mtop = B.strip_profile(orig, top)
    med = strip_median(orig, mtop)
    g = img.convert("L").load()
    x, y, tw, th = foot["x"], foot["y"], foot["w"], foot["h"]
    if x < int(w * 0.02):
        return False, "source line touches the left edge (x=%d)" % x
    if x + tw > w - 10:
        return False, "source line reaches the right edge (x end=%d)" % (x + tw)
    if y + th > h - 5:
        return False, "source line reaches the bottom edge (y end=%d)" % (y + th)
    # the row just above the letters must be the wash, not the pale frame: it
    # is compared with the same row at the right of the card, so a strip that
    # fades from brown to black is not taken for a frame
    above = sorted(g[c, max(0, y - 2)] for c in range(x, x + tw + 1, 2))
    row = sorted(g[c, max(0, y - 2)] for c in range(int(w * 0.20), int(w * 0.95), 3))
    left, rowmed = above[len(above) // 2], row[len(row) // 2]
    if left > rowmed + 45:
        return False, "source line runs onto the frame above it (%d vs %d)" % (left, rowmed)
    cols = [g[c, max(0, y - 2)] for c in range(x, x + tw + 1, 2)]
    if sum(1 for v in cols if v > rowmed + 60) > len(cols) * 0.5:
        return False, "source line sits on a pale patch (%d of %d columns)" % (
            sum(1 for v in cols if v > rowmed + 60), len(cols))
    # and the line must really be there: light or dark ink inside the box
    inner = [g[c, r] for c in range(x + 1, x + tw, 2) for r in range(y + 1, y + th)]
    if not inner:
        return False, "source line box is empty"
    ink = sum(1 for v in inner if abs(v - med) > 60)
    if ink < len(inner) * 0.06:
        return False, "source line is too faint to read (%d %% ink)" % (100 * ink // len(inner))
    return True, ""


def check_flavour(card, fix):
    """No printed flavour line may name the original card or its people."""
    pr = printing(card)
    flavour = (pr.get("flavor_text") or "").strip()
    if not flavour:
        return True, ""
    name = pr.get("name") or ""
    short = name.split(",")[0].strip()
    bad = False
    for word in (name, short):
        if len(word) > 3 and word.lower() in flavour.lower():
            bad = True
    for line in flavour.split("\n"):          # an attribution names a person
        if line.strip().startswith("\u2014"):
            bad = True
    if bad and str(card["index"]) not in fix.get("flavor", {}):
        return False, "printed flavour names the original: %s" % flavour.replace("\n", " / ")[:70]
    return True, ""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=os.path.join(ROOT, "out", "cards_real"))
    ap.add_argument("--only", help="a few card numbers, like 8,9,90")
    args = ap.parse_args()

    cards = load(os.path.join(ROOT, "data", "cards.json"))["cards"]
    if args.only:
        want = {int(x) for x in args.only.split(",") if x.strip()}
        cards = [c for c in cards if c["index"] in want]
    fix = load(os.path.join(ROOT, "data", "text_fix.json"))
    B.TEXT_FIX = fix
    fpath = os.path.join(ROOT, "data", "footer.json")
    B.FOOTER = load(fpath) if os.path.exists(fpath) else {}
    rpath = os.path.join(args.out, "report.json")
    report = load(rpath) if os.path.exists(rpath) else {}

    fails = []
    for card in cards:
        n = card["index"]
        out = os.path.join(args.out, "%03d.png" % n)
        if not os.path.exists(out):
            fails.append((n, card["display_name"], "no picture"))
            continue
        img = Image.open(out)
        if img.size[1] != 1040 or img.size[0] not in (744, 745):
            fails.append((n, card["display_name"], "wrong size %s" % (img.size,)))
            continue
        dpi = img.info.get("dpi") or (0, 0)
        if round(dpi[0]) != 300:
            fails.append((n, card["display_name"], "dpi %s" % (dpi,)))
            continue
        orig = Image.open(B.official_png(card)).convert("RGB")
        ok, why = check_power(out, orig, card)
        if not ok:
            fails.append((n, card["display_name"], why))
        ok, why = check_foot(out, orig, card, (report.get(str(n)) or {}).get("foot"))
        if not ok:
            fails.append((n, card["display_name"], why))
        ok, why = check_flavour(card, fix)
        if not ok:
            fails.append((n, card["display_name"], why))

    for n, name, why in fails:
        print("FAIL %3d %-28s %s" % (n, name, why))
    bad = len({f[0] for f in fails})
    print("\n%d of %d cards pass, %d fail" % (len(cards) - bad, len(cards), bad))
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
