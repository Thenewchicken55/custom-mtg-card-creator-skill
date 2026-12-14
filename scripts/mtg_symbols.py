#!/usr/bin/env python3
"""Real Magic mana symbols as small PNGs, for rules text we draw ourselves.

Scryfall publishes every symbol as an SVG. macOS Quick Look can turn an SVG
into a PNG, so we fetch once and keep the result in assets/symbols/.

Usage:
  python scripts/mtg_symbols.py {T} {C} {2}
"""
import os
import subprocess
import sys
import tempfile
import urllib.request

from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
OUT = os.path.join(ROOT, "assets", "symbols")
BASE = "https://svgs.scryfall.io/card-symbols/%s.svg"
UA = {"User-Agent": "PersonalProxyBuilder/1.0"}


def _key_white(path, dest, size=256):
    """Cut the white page Quick Look draws behind the symbol."""
    img = Image.open(path).convert("RGB")
    img = img.resize((size, size), Image.LANCZOS)
    px = img.load()
    seen = set()
    stack = [(0, 0), (size - 1, 0), (0, size - 1), (size - 1, size - 1)]
    mask = Image.new("L", (size, size), 255)
    mp = mask.load()
    while stack:
        x, y = stack.pop()
        if x < 0 or y < 0 or x >= size or y >= size or (x, y) in seen:
            continue
        seen.add((x, y))
        r, g, b = px[x, y]
        if min(r, g, b) < 246:
            continue
        mp[x, y] = 0
        stack += [(x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)]
    out = img.convert("RGBA")
    out.putalpha(mask)
    out.save(dest)


def ensure(symbol):
    """Path to a PNG of one symbol, made on first use."""
    name = symbol.strip("{}").upper()
    os.makedirs(OUT, exist_ok=True)
    dest = os.path.join(OUT, "%s.png" % name.replace("/", "_"))
    if os.path.exists(dest):
        return dest
    with tempfile.TemporaryDirectory() as tmp:
        svg = os.path.join(tmp, "%s.svg" % name)
        req = urllib.request.Request(BASE % name, headers=UA)
        with urllib.request.urlopen(req, timeout=30) as r:
            open(svg, "wb").write(r.read())
        subprocess.run(["qlmanage", "-t", "-s", "512", "-o", tmp, svg],
                       capture_output=True)
        png = os.path.join(tmp, "%s.svg.png" % name)
        if not os.path.exists(png):
            return None
        _key_white(png, dest)
    return dest


def ensure_many(symbols):
    return {s: ensure(s) for s in symbols}


if __name__ == "__main__":
    for s in (sys.argv[1:] or ["{T}"]):
        print(s, ensure(s))
