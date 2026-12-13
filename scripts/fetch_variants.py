#!/usr/bin/env python3
"""Download several high quality picture variants per card from image search.

Source: DuckDuckGo image search (same results Google shows, no key needed).
Each card gets its own folder: art/variants/001/01.jpg, 02.jpg, ...
Everything is written to art/variants.json: query, source page, size.

Usage:
  python scripts/fetch_variants.py --only 1,2,3 --count 4
  python scripts/fetch_variants.py --all --count 4
  python scripts/fetch_variants.py --all --missing   # only cards with no variants yet
"""
import argparse
import concurrent.futures as futures
import io
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request

from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DATA = os.path.join(ROOT, "data", "cards.json")
VAR_DIR = os.path.join(ROOT, "art", "variants")
INDEX = os.path.join(ROOT, "art", "variants.json")
UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 "
      "(KHTML, like Gecko) Version/17.0 Safari/605.1.15")

MIN_WIDTH = 1000
MIN_HEIGHT = 640
MAX_BYTES = 9 * 1024 * 1024
MAX_STORE_WIDTH = 2600
TARGET_ASPECT = 1.5

# shops and wallpaper farms: wrong kind of picture for a card
JUNK = ("funko", "amazon.", "ebay.", "aliexpress", "redbubble", "teepublic",
        "etsy.", "pinterest.", "walmart.", "target.com", "shopify",
        "boardgamesstore", "cardport", "nextleveluy", "merch", "poster",
        "t-shirt", "tshirt", "mug", "sticker", "wallpapercave", "wallpaperaccess",
        "lookaside", "stockphoto", "shutterstock", "istockphoto", "dreamstime",
        "alibaba", "dhgate", "wish.com", "temu")
GOOD = ("fandom.com", "wikia.nocookie", "wikipedia.org", "wikiru", ".wiki",
        "myanimelist", "anidb", "imdb", "reddit.com", "imgur.com")


def get(url, headers=None, timeout=30):
    req = urllib.request.Request(url, headers=dict({"User-Agent": UA}, **(headers or {})))
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def search(query, pages=1):
    """DuckDuckGo image results for one query."""
    html = get("https://duckduckgo.com/?" + urllib.parse.urlencode(
        {"q": query, "iax": "images", "ia": "images"})).decode("utf-8", "ignore")
    m = re.search(r'vqd=["\']?([\d-]+)', html)
    if not m:
        raise RuntimeError("no vqd token")
    vqd = m.group(1)
    out = []
    for page in range(pages):
        url = "https://duckduckgo.com/i.js?" + urllib.parse.urlencode(
            {"l": "us-en", "o": "json", "q": query, "vqd": vqd,
             "f": ",,,", "p": str(page + 1)})
        data = json.loads(get(url, {"Referer": "https://duckduckgo.com/"}).decode())
        out.extend(data.get("results", []))
        if not data.get("next"):
            break
        time.sleep(0.4)
    return out


def score(result):
    w, h = result.get("width") or 0, result.get("height") or 0
    url = (result.get("image") or "").lower()
    if w < MIN_WIDTH or h < MIN_HEIGHT:
        return -1
    if not re.search(r"\.(jpe?g|png|webp)(\?|$)", url):
        return -1
    if any(j in url for j in JUNK):
        return -1
    aspect = w / float(h)
    if aspect < 1.0 or aspect > 2.6:
        return -1
    closeness = 1.0 - min(abs(aspect - TARGET_ASPECT) / TARGET_ASPECT, 1.0)
    s = (w * (0.4 + 0.6 * closeness)) / 1000.0
    if any(g in url for g in GOOD):
        s *= 1.6
    return s


def save_image(url, path):
    raw = get(url, timeout=45)
    if len(raw) > MAX_BYTES or len(raw) < 20 * 1024:
        raise IOError("size %d bytes" % len(raw))
    im = Image.open(io.BytesIO(raw))
    im.load()
    if im.mode not in ("RGB", "L"):
        im = im.convert("RGB")
    elif im.mode == "L":
        im = im.convert("RGB")
    w, h = im.size
    if w < MIN_WIDTH * 0.8 or h < MIN_HEIGHT * 0.8:
        raise IOError("too small after decode: %dx%d" % (w, h))
    if w > MAX_STORE_WIDTH:
        im = im.resize((MAX_STORE_WIDTH, int(h * MAX_STORE_WIDTH / float(w))),
                       Image.LANCZOS)
    im.save(path, "JPEG", quality=92)
    return im.size


def do_card(card, count, index, skip=0, pages=2, wide=False):
    num = card["index"]
    query = card.get("search_query") or "%s %s" % (card["display_name"], card["franchise"])
    existing = list((index or {}).get(str(num), {}).get("variants", []))
    skip = skip or len(existing)

    queries = [query]
    if wide and not card.get("search_query"):
        queries = [query,
                   "%s %s character" % (card["display_name"], card["franchise"]),
                   "%s anime" % card["display_name"],
                   "%s hd" % card["display_name"]]
    results = []
    seen_url = set()
    try:
        for q in queries:
            for r in search(q, pages=pages):
                u = (r.get("image") or "").split("?")[0]
                if u and u not in seen_url:
                    seen_url.add(u)
                    results.append(r)
    except Exception as e:
        if not results:
            return num, [], "search failed: %s" % e

    ranked = [(score(r), r) for r in results]
    ranked = [x for x in ranked if x[0] > 0]
    ranked.sort(key=lambda x: -x[0])

    folder = os.path.join(VAR_DIR, "%03d" % num)
    os.makedirs(folder, exist_ok=True)
    kept, seen = [], set()
    for old in existing:
        seen.add((old.get("source_url") or "").split("?")[0])
    for sc, res in ranked:
        if len(kept) >= count:
            break
        url = res["image"]
        key = url.split("?")[0]
        if key in seen:
            continue
        seen.add(key)
        path = os.path.join(folder, "%02d.jpg" % (skip + len(kept) + 1))
        try:
            size = save_image(url, path)
        except Exception:
            continue
        kept.append({"file": os.path.relpath(path, ROOT),
                     "source_url": url, "page": res.get("url"),
                     "width": size[0], "height": size[1],
                     "found_width": res.get("width"), "found_height": res.get("height"),
                     "query": query})
        time.sleep(0.15)

    if index is not None:
        index[str(num)] = {"query": query, "variants": existing + kept}
    return num, kept, None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", help="comma separated card numbers")
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--missing", action="store_true", help="skip cards that already have variants")
    ap.add_argument("--count", type=int, default=4)
    ap.add_argument("--skip", type=int, default=0,
                    help="skip the first N results and add more pictures")
    ap.add_argument("--jobs", type=int, default=3)
    ap.add_argument("--pages", type=int, default=2)
    ap.add_argument("--wide", action="store_true",
                    help="search several queries per card for more options")
    args = ap.parse_args()

    os.makedirs(VAR_DIR, exist_ok=True)
    with open(DATA) as f:
        cards = json.load(f)["cards"]
    if args.only:
        wanted = {int(x) for x in args.only.split(",") if x.strip()}
        cards = [c for c in cards if c["index"] in wanted]
    elif not args.all:
        ap.error("give --only N,N or --all")

    index = {}
    if os.path.exists(INDEX):
        with open(INDEX) as f:
            index = json.load(f)
    if args.missing:
        cards = [c for c in cards
                 if not index.get(str(c["index"]), {}).get("variants")]

    done, empty = 0, []
    with futures.ThreadPoolExecutor(max_workers=args.jobs) as pool:
        jobs = [pool.submit(do_card, c, args.count, index, args.skip,
                            args.pages, args.wide) for c in cards]
        for fut in futures.as_completed(jobs):
            num, kept, err = fut.result()
            done += 1
            if kept:
                print("[%3d/%3d] %03d  %d variants" % (done, len(cards), num, len(kept)),
                      flush=True)
            else:
                empty.append((num, err))
                print("[%3d/%3d] %03d  NONE  %s" % (done, len(cards), num, err),
                      flush=True)
            with open(INDEX, "w") as f:
                json.dump(index, f, indent=1)

    total = sum(len(v.get("variants", [])) for v in index.values())
    print("\n%d pictures for %d cards (target %d each)"
          % (total, len(index), args.count))
    if empty:
        print("no picture:", [n for n, _ in empty])
    return 0


if __name__ == "__main__":
    sys.exit(main())
