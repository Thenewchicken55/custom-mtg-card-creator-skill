# Custom MTG card creator

Tools that turn a deck list into print-ready custom Magic cards, where every card
keeps its real frame, fonts and rules text and shows a picture from a show instead.

Customize a card:
<img width="2432" height="1324" alt="image" src="https://github.com/user-attachments/assets/75787f12-83b2-4f2d-921d-4346c85607c8" />

Build a deck:
<img width="2432" height="1324" alt="image" src="https://github.com/user-attachments/assets/ae8a6480-85fc-4149-8fcd-82fa029c85c5" />


https://github.com/Thenewchicken55/custom-mtg-card-creator-skill

Start with [SKILL.md](SKILL.md). Known problems and fixes are in [TODO.md](TODO.md).

## What is in here

| File | What it does |
|------|--------------|
| `scripts/studio.py` | **One site** on http://127.0.0.1:8800: pictures, upload, crop, notes, the whole deck |
| `start_pages.sh` | Start or stop the studio |
| `scripts/build_data.py` | Read a plan workbook, verify every card on Scryfall, write `data/cards.json` |
| `scripts/fetch_variants.py` | Search pictures per card, 10 or more per card, into `art/variants/` |
| `scripts/build_real_cards.py` | Build the card: real frame, swapped art, real title font, source line |
| `scripts/impose.py` | 9-up US-Letter sheets with cut marks |
| `scripts/preview.py` | Contact sheets of every card |
| `scripts/update_workbook.py` | Write progress back into a copy of the plan workbook |
| `scripts/pick_images.py` | Old page: pick a picture per card only |
| `scripts/review_cards.py` | Old page: notes and style only |
| `scripts/adjust_cards.py` | Old page: crop only |
| `scripts/crop_cards.py` | Old page: crop only, first version |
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
.venv/bin/python scripts/build_real_cards.py --all --style auto
./start_pages.sh                                    # studio on http://127.0.0.1:8800
.venv/bin/python scripts/impose.py
```

The tools expect to sit at the root of a working folder: `scripts/`, `data/`,
`art/`, `out/`, `assets/fonts/` next to each other.

## The studio (one site)

```sh
./start_pages.sh            # http://127.0.0.1:8800
./start_pages.sh stop
```

Three parts, one page:

- **Fix a card.** Left: the card as it prints, with the real frame, name bar and
  text box. Drag the picture inside it to move it, scroll or use the slider to
  scale it. Right: every picture found for this card, so you can click a better
  one. Buttons: *Upload your own picture*, *Get more pictures* (search again),
  *Automatic* (reset the crop), *Full art* / *Art window*, *Save and rebuild*.
- **All cards.** The whole deck as a grid. Cards with no picture yet have a red
  edge. Click a card to work on it.
- **Notes.** One text box per card, saved with *Save note*.

What the buttons write:

| Action | File |
|--------|------|
| Click a picture | `art/picks.json` (with *Save and rebuild*) |
| Upload a picture | `art/variants/<NNN>/` and `art/variants.json`, then the pick |
| Drag or scale | `data/framing.json` (`x`, `y`, `zoom`) |
| Full art / Art window | `data/styles.json` |
| Save note | `data/review.json` |

A rebuild of one card takes about one second. The picture you see while dragging
is drawn behind the finished card with the art area cut out, so nothing is
rebuilt until you press *Save and rebuild*.

## Licence and use

The code is free to use. Card names, rules text, frames and the Magic fonts belong
to Wizards of the Coast. Pictures belong to their studios. Make these cards for
yourself and your playgroup. Do not sell them.
