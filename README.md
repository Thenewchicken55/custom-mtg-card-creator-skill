# Custom MTG card creator

Tools that turn a deck list into print-ready custom Magic cards, where every card
keeps its real frame, fonts and rules text and shows a picture from a show instead.

https://github.com/Thenewchicken55/custom-mtg-card-creator-skill

Start with [SKILL.md](SKILL.md). Known problems and fixes are in [TODO.md](TODO.md).

## What is in here

| File | What it does |
|------|--------------|
| `scripts/build_data.py` | Read a plan workbook, verify every card on Scryfall, write `data/cards.json` |
| `scripts/fetch_variants.py` | Search pictures per card, 10 or more per card, into `art/variants/` |
| `scripts/pick_images.py` | Local page: pick a picture per card, get more, or upload your own |
| `scripts/build_real_cards.py` | Build the card: real frame, swapped art, real title font, source line |
| `scripts/adjust_cards.py` | Local page: change the picture, upload your own, drag and scale it, rebuild the card |
| `scripts/review_cards.py` | Local page: review cards one at a time, note what is wrong, rebuild a card |
| `start_pages.sh` | Start or stop all the local pages in one go |
| `scripts/impose.py` | 9-up US-Letter sheets with cut marks |
| `scripts/preview.py` | Contact sheets of every card |
| `scripts/update_workbook.py` | Write progress back into a copy of the plan workbook |

## Setup

```sh
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
mkdir -p assets/fonts data art out
```

Fetch the fonts (they are proprietary, so they are not committed):

```sh
for f in beleren-b.ttf beleren-bsc.ttf mplantin.ttf mplantin-i.ttf gotham-medium.ttf; do
  curl -s -o "assets/fonts/$f" "https://cardconjurer.app/fonts/$f"
done
```

Put your card plan in `data/cards.json`. `data/cards.example.json` shows the
shape, two cards long.

## Quick run

```sh
.venv/bin/python scripts/fetch_variants.py --all --count 10 --wide
.venv/bin/python scripts/pick_images.py 8800        # open http://127.0.0.1:8800
.venv/bin/python scripts/build_real_cards.py --all
.venv/bin/python scripts/adjust_cards.py 8803      # open http://127.0.0.1:8803
.venv/bin/python scripts/review_cards.py 8801      # open http://127.0.0.1:8801
.venv/bin/python scripts/impose.py
```

The tools expect to sit at the root of a working folder: `scripts/`, `data/`,
`art/`, `out/`, `assets/fonts/` next to each other.

## Licence and use

The code is free to use. Card names, rules text, frames and the Magic fonts belong
to Wizards of the Coast. Pictures belong to their studios. Make these cards for
yourself and your playgroup. Do not sell them.
