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
| `scripts/rules_text.py` | Set the rules text again in MPlantin when the real text writes the old card name |
| `scripts/mtg_symbols.py` | Download the real mana symbols once, as PNG, for that text |
| `scripts/impose.py` | Print the finished cards 3 x 3 at real Magic size, on Letter and A4 |
| `scripts/check_print.py` | Check the print PDFs: paper, page count, card size and card order |
| `scripts/preview.py` | Contact sheets of every card |
| `scripts/update_workbook.py` | Write progress back into a copy of the plan workbook |
| `scripts/pick_images.py` | Old page: pick a picture per card only |
| `scripts/review_cards.py` | Old page: notes and style only |
| `scripts/adjust_cards.py` | Old page: crop only |
| `scripts/crop_cards.py` | Old page: crop only, first version |

## Setup

```sh
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
mkdir -p assets/fonts data art out
```

Fetch the fonts (they are proprietary, so they are not committed):

```sh
for f in beleren-b.ttf beleren-bsc.ttf mplantin-i.ttf gotham-medium.ttf; do
  curl -s -o "assets/fonts/$f" "https://cardconjurer.app/fonts/$f"
done
curl -s -o assets/fonts/mplantin.ttf \
  "https://github.com/AlexandreArpin/mtg-font/raw/refs/heads/master/fonts/Mplantin.ttf"
```

The `mplantin.ttf` on cardconjurer.app has a broken glyph table: Pillow cannot
render it. The copy above works.

Put your card plan in `data/cards.json`. `data/cards.example.json` shows the
shape, two cards long.

## Quick run

```sh
.venv/bin/python scripts/fetch_variants.py --all --count 10 --wide
.venv/bin/python scripts/build_real_cards.py --all --style auto
.venv/bin/python scripts/check_cards.py             # every built card must pass
./start_pages.sh                                    # studio on http://127.0.0.1:8800
.venv/bin/python scripts/impose.py                  # Letter and A4 print PDFs
.venv/bin/python scripts/check_print.py             # verify paper and card size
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

## When the text writes the old card name

Some real cards write their own name in the rules text ("Mana Crypt deals 3
damage to you"), or name their character in the flavour text ("...and Avacyn
emerged"). Under a new title that reads wrong.

`data/text_fix.json` lists those cards:

```json
{
  "cards": [7, 40, 100],
  "flavor": {"81": "A thunderous explosion ... and Superman emerged ..."}
}
```

For each number the builder wipes the printed rules text with the colours of the
box itself (the picture behind the box stays where it was), sets the same words
again in MPlantin inside the real box, and writes the display name where the
card speaks about itself. The mana symbols are the real ones:
`scripts/mtg_symbols.py` downloads them once from Scryfall into
`assets/symbols/`.

The text comes from Scryfall, so it is the current official wording. An old
printing that said "Sacrifice Scalding Tarn" now reads "Sacrifice Julius
Novachrono"; a newer one that said "this artifact" also gets the new name.
Words inside quotes are left alone, because they talk about other creatures.

Card 12 (Urza's Saga) keeps its chapter words under `"saga"` in the same file:
they sit in three boxes around the Saga badges and get their own pass (see
SKILL.md step 6b).

## Printing the deck

```sh
.venv/bin/python scripts/impose.py        # all 100 cards, Letter + A4
.venv/bin/python scripts/check_print.py   # fail if a card is the wrong size
```

`impose.py` reads the finished cards from `out/cards_real/` (not the old
synthetic renderer) and writes:

| File | What it is |
|------|------------|
| `out/print/deck-letter.pdf` | 12 pages, 3 x 3 cards each, US Letter |
| `out/print/deck-a4.pdf` | the same 12 pages on A4 |
| `out/print/letter/sheet-NN.pdf` | one Letter sheet per file, for reprints |
| `out/print/a4/sheet-NN.pdf` | one A4 sheet per file |
| `out/print/README.txt` | the print settings, repeated beside the files |

Each card is placed at **63.5 x 88.9 mm (2.5 x 3.5 in)**, the real Magic card
trim, with 0.5 mm of edge-extended picture outside the trim as bleed. The
3 x 3 grid is 193.5 x 269.7 mm, so it fits Letter and A4 with a printable
margin all round. Do not let the printer scale: choose **100% / Actual size**,
not "fit to page". Cut on the dashed trim lines; a 3.5 mm corner rounder gives
the rounded corners.

`check_print.py` verifies both PDFs: page size, page count, 9 cards per page
(except the last), the exact 63.5 x 88.9 mm trim, at least 4 mm to the paper
edge, and that every placed picture is the expected card in the right order.

## Licence and use

The code is free to use. Card names, rules text, frames and the Magic fonts belong
to Wizards of the Coast. Pictures belong to their studios. Make these cards for
yourself and your playgroup. Do not sell them.
