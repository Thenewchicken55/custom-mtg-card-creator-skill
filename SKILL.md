---
name: custom-mtg-card-creator
description: Build print-ready custom Magic: The Gathering cards that put a picture from a cartoon, anime or film on a real Magic card. Use the official card image for the frame, fonts and rules text, swap only the art window, write the new name in Beleren. Includes a picture picker with upload, a card review page and 9-up print sheets.
---

# Custom MTG card creator

Make a 100-card deck of "crossover" proxies: each card shows a character or place
from a show you like, on the exact frame, fonts and rules text of a real Magic card.

Hard rule of this kit: **never redraw the frame.** The frame, mana symbols, type
line, rules text, set symbol and copyright line all come from the official card
image. Only two things change: the art window and the card name. This is what
makes the card look real instead of hand drawn.

Personal and playgroup use only. Do not sell the cards.

## When to use

- The user has a deck list (spreadsheet) that maps real Magic cards to show
  characters or items.
- The user wants physical proxy cards they can print at home.
- The user rejects drawn or AI-generated frames and wants real card frames.

## Pipeline

1. **Card data** - `scripts/build_data.py` reads a plan workbook and writes
   `data/cards.json`. Each card needs `index`, `display_name`, `franchise`,
   `character`, `rules_identity` and a `scryfall` block with the exact card data.
   Card data comes from Scryfall. Cache every response under
   `data/scryfall_cache/<NNN>_<slug>.json`.
2. **Pictures** - `scripts/fetch_variants.py --only 1,2,3 --count 10 --wide`
   searches DuckDuckGo images and saves numbered files to
   `art/variants/<NNN>/01.jpg ...`. The index is `art/variants.json`.
3. **Pick** - `scripts/pick_images.py 8800` serves a local page. One card at a
   time, all candidates as thumbnails, a click or a key 1-9 picks one, "Get more
   pictures" pulls more, "Upload your own picture" adds a local file.
   Choices go to `art/picks.json`.
3b. **The studio** - `scripts/studio.py 8800` is the one page the user works in.
   It has three parts:
   - **Fix a card**: the card with its real frame, the candidate pictures as
     thumbnails, an upload button, "Get more pictures", drag + wheel scaling.
     "Save and rebuild" writes the pick to `art/picks.json` and `x`, `y`, `zoom`
     to `data/framing.json`, then rebuilds that card. "Full art" / "Art window"
     switches the look and writes `data/styles.json`.
   - **All cards**: the deck as a grid; click a card to work on it.
   - **Notes**: a text box per card, saved to `data/review.json`.
   The page shows how much room the picture has in pixels. A wide picture fills
   the card height exactly, so it can only move sideways until it is zoomed in.
   The single-page tools (`pick_images.py`, `review_cards.py`,
   `adjust_cards.py`, `crop_cards.py`) still work on their own ports.
4. **Build** - `scripts/build_real_cards.py --all` writes 745 x 1040 px PNG at
   300 DPI to `out/card_review/`.
5. **Review** - `scripts/review_cards.py 8801` serves a page with one finished
   card at a time, a note box per card, and style buttons that rebuild the card
   you are looking at. Notes go to `data/review.json`, style choices to
   `data/styles.json`.
   `./start_pages.sh` starts the studio and keeps it running.
6. **Print** - `scripts/impose.py` makes 9-up US-Letter sheets, 63 x 88 mm per
   card, with cut marks. Print at 100 %, no "fit to page".

## How the builder works

`build_real_cards.py` for one card:

1. Load the official PNG (745 x 1040) and the official `art_crop`, both from the
   cached Scryfall JSON.
2. Find the art window: match the art crop against the card, coarse search on a
   1/4 copy then a fine search at full size. Landscape windows search widths
   0.80-0.93 of the card width; tall windows (Sagas) search 0.26-0.50 and x
   0.30-0.90. A match score above about 8 means the window is wrong: check it.
3. Place the picture: `cover` always (crop to fill). `x`, `y`, `zoom` in
   `data/framing.json` move it. The crop page writes these.
   `extend` and `contain` still exist but they put blurred bands on the card and
   they looked bad on a real full-art card: do not use them.
4. Write the name: take one clean column of the real bar (`0.56-0.73 x width`),
   stretch it over the bar to wipe the old name, keep the bar's gradient, then
   paste back the real right end of the bar and the mana box from `0.745 x width`.
   Draw the new name in Beleren Bold, shrunk to fit. Never rebuild the bar as a
   flat colour: ornate frames turn grey.
5. Full art style: picture over the whole card, real name bar, real mana box,
   real text box pasted back from `y = art_bottom + 6` down.
6. Bottom line: replaces the collector/artist line with
   `<number> <rarity> · <SET> · EN` and `<FRANCHISE> — <Character>` in Gotham.
7. Identity strip: small italic "based on <real card>" inside the art.

Automatic style choice (`--style auto`): full art by default; window style when
the picture has a plain white edge, or when the frame has no rules text under the
art (Saga-type frames).

## Fonts

The fonts are proprietary and are **not** in this repo. Fetch them once:

```sh
mkdir -p assets/fonts
for f in beleren-b.ttf beleren-bsc.ttf mplantin.ttf mplantin-i.ttf gotham-medium.ttf; do
  curl -s -o "assets/fonts/$f" "https://cardconjurer.app/fonts/$f"
done
```

Beleren Bold is the real card title font. MPlantin is the small italic line.
Gotham Medium is the collector line.

## Commands

```sh
python -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python scripts/fetch_variants.py --all --count 10 --wide   # pictures
.venv/bin/python scripts/pick_images.py 8800                         # pick
.venv/bin/python scripts/build_real_cards.py --all                   # build
.venv/bin/python scripts/review_cards.py 8801                        # review
.venv/bin/python scripts/studio.py 8800                               # one site
.venv/bin/python scripts/impose.py                                   # print sheets
```

## Card data model

```json
{
  "index": 1,
  "display_name": "Monkey D. Luffy",
  "franchise": "One Piece",
  "character": "Monkey D. Luffy",
  "type": "Character / entity",
  "theme": "Straw Hat captain",
  "art_direction": "Original illustration concept featuring ...",
  "search_query": "optional custom image search words",
  "rules_identity": "Kenrith, the Returned King",
  "scryfall": {"name": "...", "set": "...", "collector_number": "...", "rarity": "..."}
}
```

`search_query` overrides the default "<name> <show>" search. Use it when a name
is generic: "Vampire Killer Castlevania whip" returns whips, "Vampire Killer
Castlevania" returns the Buffy TV show.

## Changing a card concept

The user changes their mind often. To swap a card to a different character or show:

1. Back up `data/cards.json`.
2. Update `display_name`, `character`, `franchise`, `type`, `theme`,
   `art_direction`, `search_query`, `rules_identity` stays the same card.
3. Delete the card's entry from `art/picks.json` and `art/variants.json`, and
   delete `art/variants/<NNN>/`.
4. Fetch new pictures and let the user pick.

Keep the real Magic card fixed. Only the show side changes.

## Print geometry

- Card 63 x 88 mm, bleed 2 mm. 3 mm bleed does not fit 9-up Letter
  (3 x (88 + 6) = 282 mm > 279.4 mm).
- 9-up grid on Letter: 3 columns x 3 rows, 201 x 276 mm block.
- Art window aspect inside a real frame is about 1.9-2.0, not 1.5.

See `TODO.md` for known problems and workarounds.

Repo: https://github.com/Thenewchicken55/custom-mtg-card-creator-skill
