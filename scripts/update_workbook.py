#!/usr/bin/env python3
"""Write production status back into a COPY of the workbook.

The original file is never touched. Reads data/cards.json and the art folder,
then fills columns T (verification), Z (artwork status), AA (proof status)
and J (status) in "Crossover Card Print Plan".

Usage:
  python scripts/update_workbook.py
"""
import json
import os
import shutil
import sys

import openpyxl

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SRC = os.path.join(ROOT, "Kenrith_Crossover_Print_Production_Plan.xlsx")
DST = os.path.join(ROOT, "Kenrith_Crossover_Print_Production_Plan_updated.xlsx")
DATA = os.path.join(ROOT, "data", "cards.json")

COL_STATUS, COL_VERIFY, COL_ART, COL_PROOF = 10, 20, 26, 27   # J, T, Z, AA


def main():
    with open(DATA) as f:
        cards = json.load(f)["cards"]
    shutil.copyfile(SRC, DST)
    wb = openpyxl.load_workbook(DST)
    ws = wb["Crossover Card Plan"]

    counts = {"verified": 0, "art": 0}
    for card in cards:
        row = card["index"] + 1
        sf = card.get("scryfall") or {}
        if card.get("verified"):
            ws.cell(row, COL_VERIFY).value = (
                "Verified on Scryfall: %s, %s %s"
                % (sf.get("name"), (sf.get("set") or "").upper(),
                   sf.get("collector_number") or "")
            )
            counts["verified"] += 1
        else:
            ws.cell(row, COL_VERIFY).value = "NOT RESOLVED - check card name"

        art_path = os.path.join(ROOT, card.get("art_file") or "")
        if os.path.exists(art_path):
            ws.cell(row, COL_ART).value = "Art ready (%s)" % os.path.basename(art_path)
            if ws.cell(row, COL_STATUS).value in (None, "", "Planned"):
                ws.cell(row, COL_STATUS).value = "Art ready"
            counts["art"] += 1

    wb.save(DST)
    print("wrote", os.path.relpath(DST, ROOT))
    print("verified rows: %d/%d, art ready: %d/%d"
          % (counts["verified"], len(cards), counts["art"], len(cards)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
