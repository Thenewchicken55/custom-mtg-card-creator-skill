#!/usr/bin/env python3
"""Build data/cards.json from the workbook + verified Scryfall card data.

Reads the "Crossover Card Plan" sheet, looks every original card up on
Scryfall (cached in data/scryfall_cache/), and writes one JSON record per
card with the exact rules data. No rules text is ever typed by hand.

Usage:
  python scripts/build_data.py            # use cache when present
  python scripts/build_data.py --refresh  # re-download every card
"""
import argparse
import json
import os
import re
import sys
import time
import urllib.request

import openpyxl

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
XLSX = os.path.join(ROOT, "Kenrith_Crossover_Print_Production_Plan.xlsx")
DATA_DIR = os.path.join(ROOT, "data")
CACHE = os.path.join(DATA_DIR, "scryfall_cache")
OUT_JSON = os.path.join(DATA_DIR, "cards.json")
UA = "KenrithCrossoverPlan/1.0 (personal proxy project)"

# Workbook sheet 6 columns
COLS = {
    "index": "A",
    "category": "B",
    "original": "C",
    "franchise": "D",
    "character": "E",
    "type": "F",
    "theme": "G",
    "confidence": "H",
    "implementation_note": "I",
    "status": "J",
    "display_name": "K",
    "rules_identity": "L",
    "frame_direction": "M",
    "art_direction": "N",
    "composition": "O",
    "palette": "P",
    "flavor_cue": "Q",
    "card_type_mana_pt": "R",
    "oracle_text_costs": "S",
    "verification_status": "T",
    "rules_reference": "U",
    "print_size": "V",
    "bleed": "W",
    "safe_margin": "X",
    "export_target": "Y",
    "artwork_status": "Z",
    "proof_status": "AA",
}

STYLE = {
    "A": ("clean cel-shaded illustration, crisp confident line work, flat vibrant "
          "colours, soft rim light, original character design"),
    "B": ("painterly gouache illustration, visible brush texture, warm film-like "
          "light, rich shadows, original character design"),
}
NO_TEXT = ("no text, no lettering, no logos, no watermark, no card frame, "
           "no borders, do not copy any existing official artwork")


def mm_str(value, default):
    """'63 x 88 mm trim' -> 63.0"""
    m = re.search(r"(\d+(?:\.\d+)?)", str(value or ""))
    return float(m.group(1)) if m else default


def slug(text):
    s = re.sub(r"[^a-z0-9]+", "-", (text or "").lower()).strip("-")
    return s or "card"


def read_plan_rows():
    """Rows of the plan sheet, keyed by column letter (A..AA)."""
    wb = openpyxl.load_workbook(XLSX, data_only=True)
    ws = wb["Crossover Card Plan"]
    rows = []
    for r in range(2, ws.max_row + 1):
        rec = {}
        for col in range(1, ws.max_column + 1):
            cell = ws.cell(row=r, column=col)
            rec[cell.column_letter] = cell.value
        if not any(v is not None and str(v).strip() for v in rec.values()):
            continue
        rows.append(rec)
    return rows


def read_decklist():
    wb = openpyxl.load_workbook(XLSX, data_only=True)
    ws = wb["100-Card Decklist"]
    cards = []
    for row in ws.iter_rows(values_only=True):
        if not row or not isinstance(row[0], (int, float)):
            continue
        cards.append({"n": int(row[0]), "category": row[1], "name": row[2]})
    return cards


def scryfall_batch(names):
    """Return {lower_name: card}. Max 75 identifiers per request."""
    found = {}
    for i in range(0, len(names), 75):
        chunk = names[i:i + 75]
        body = json.dumps({"identifiers": [{"name": n} for n in chunk]}).encode()
        req = urllib.request.Request(
            "https://api.scryfall.com/cards/collection",
            data=body,
            headers={"Content-Type": "application/json",
                     "User-Agent": UA,
                     "Accept": "application/json"},
        )
        with urllib.request.urlopen(req, timeout=60) as r:
            payload = json.load(r)
        for card in payload.get("data", []):
            found[card["name"].lower()] = card
        for nf in payload.get("not_found", []):
            print("  NOT FOUND on Scryfall:", nf.get("name"))
        time.sleep(0.15)
    return found


def slim(card):
    """Keep the fields the renderer needs."""
    faces = []
    for face in card.get("card_faces") or []:
        faces.append({
            "name": face.get("name"),
            "mana_cost": face.get("mana_cost"),
            "type_line": face.get("type_line"),
            "oracle_text": face.get("oracle_text"),
            "power": face.get("power"),
            "toughness": face.get("toughness"),
        })
    legal = card.get("legalities") or {}
    return {
        "name": card.get("name"),
        "mana_cost": card.get("mana_cost"),
        "type_line": card.get("type_line"),
        "oracle_text": card.get("oracle_text"),
        "power": card.get("power"),
        "toughness": card.get("toughness"),
        "loyalty": card.get("loyalty"),
        "colors": card.get("colors"),
        "color_identity": card.get("color_identity"),
        "set": card.get("set"),
        "set_name": card.get("set_name"),
        "collector_number": card.get("collector_number"),
        "rarity": card.get("rarity"),
        "layout": card.get("layout"),
        "scryfall_uri": card.get("scryfall_uri"),
        "commander_legality": legal.get("commander"),
        "card_faces": faces or None,
    }


def art_prompt(record, style="A"):
    """Build one image prompt from the workbook's own art columns."""
    direction = (record.get("art_direction") or "")
    if "character portrait" in direction:
        shot = "Dynamic character portrait, subject fills the frame"
    elif "location art" in direction or "landscape" in direction:
        shot = "Wide establishing scene of the place"
    else:
        shot = "Centred subject with a readable background"
    theme = (record.get("flavor_cue") or record.get("theme") or "").strip().rstrip(".")
    place = record.get("franchise") or ""
    palette = (record.get("palette") or "").split(";")[0].strip()
    return (
        "{name} from {place}. {theme}. {shot}. Palette: {palette}. "
        "{style}. {no_text}."
    ).format(
        name=record["display_name"], place=place, theme=theme, shot=shot,
        palette=palette, style=STYLE[style], no_text=NO_TEXT,
    )


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--refresh", action="store_true", help="ignore the cache")
    args = ap.parse_args()

    os.makedirs(CACHE, exist_ok=True)
    plan = read_plan_rows()
    deck = read_decklist()
    print("workbook rows: %d crossover / %d decklist" % (len(plan), len(deck)))

    records = []
    for row in plan:
        rec = {key: (row.get(col) if row.get(col) is not None else "")
               for key, col in COLS.items()}
        rec["index"] = int(rec["index"])
        rec["display_name"] = str(rec["display_name"]).strip()
        rec["original"] = str(rec["original"]).strip()
        rec["franchise"] = str(rec["franchise"]).strip()
        rec["palette"] = str(rec["palette"]).strip()
        rec["flavor_cue"] = str(rec["flavor_cue"]).strip()
        rec["art_direction"] = str(rec["art_direction"]).strip()
        rec["frame_direction"] = str(rec["frame_direction"]).strip()
        rec["composition"] = str(rec["composition"]).strip()
        rec["artwork_status"] = str(rec["artwork_status"]).strip()
        rec["proof_status"] = str(rec["proof_status"]).strip()
        rec["print"] = {
            "trim_w_mm": mm_str(rec["print_size"], 63.0),
            "trim_h_mm": 88.0,
            "bleed_mm": mm_str(rec["bleed"], 3.0),
            "safe_mm": mm_str(rec["safe_margin"], 3.0),
            "export_target": rec["export_target"],
        }
        rec["art_file"] = "art/art-%03d.jpg" % rec["index"]
        records.append(rec)

    # cache first, then one batch request for what is missing
    cache_hits, needed = {}, []
    for rec in records:
        path = os.path.join(CACHE, "%03d_%s.json" % (rec["index"], slug(rec["original"])))
        rec["_cache_path"] = path
        if os.path.exists(path) and not args.refresh:
            with open(path) as f:
                cache_hits[rec["original"].lower()] = json.load(f)
        else:
            needed.append(rec["original"])

    fetched = scryfall_batch(needed) if needed else {}
    print("scryfall: %d from cache, %d downloaded" % (len(cache_hits), len(fetched)))

    unresolved = []
    for rec in records:
        raw = cache_hits.get(rec["original"].lower()) or fetched.get(rec["original"].lower())
        if not raw:
            unresolved.append(rec["original"])
            rec["scryfall"] = None
            rec["verified"] = False
            continue
        with open(rec.pop("_cache_path"), "w") as f:
            json.dump(raw, f)
        rec["scryfall"] = slim(raw)
        rec["verified"] = bool(rec["scryfall"]["oracle_text"] or rec["scryfall"]["card_faces"])
        rec["art_prompt"] = art_prompt(rec, "A")
        rec["art_prompt_alt"] = art_prompt(rec, "B")

    # name check: Scryfall sometimes returns a split/adventure name
    mismatched = [r["original"] for r in records
                  if r["scryfall"] and r["scryfall"]["name"].lower() != r["original"].lower()]

    meta = {
        "source_workbook": os.path.basename(XLSX),
        "deck_cards": len(deck),
        "crossover_rows": len(records),
        "resolved": sum(1 for r in records if r["verified"]),
        "trim_mm": [63, 88],
        "bleed_mm": 2,
        "safe_mm": 3,
        "art_style": "A: cel-shaded (consistent across all cards)",
    }
    with open(OUT_JSON, "w") as f:
        json.dump({"meta": meta, "cards": records}, f, indent=1)

    print("wrote", OUT_JSON)
    print("resolved %d/%d" % (meta["resolved"], len(records)))
    if mismatched:
        print("name differs from Scryfall:", mismatched)
    if unresolved:
        print("UNRESOLVED:", unresolved)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
