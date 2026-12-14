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
   300 DPI to `out/cards_real/`. Run `scripts/check_cards.py` before using them.
5. **Review** - `scripts/review_cards.py 8801` serves a page with one finished
   card at a time, a note box per card, and style buttons that rebuild the card
   you are looking at. Notes go to `data/review.json`, style choices to
   `data/styles.json`.
   `./start_pages.sh` starts the studio and keeps it running.
6. **Print** - `scripts/impose.py` reads the finished PNGs and makes 3 x 3
   sheets on US Letter and A4. Each card is placed at the real Magic trim,
   63.5 x 88.9 mm (2.5 x 3.5 in), with 0.5 mm bleed and dashed cut lines.
   Print at 100 % / actual size, never "fit to page". Then run
   `scripts/check_print.py` to verify paper, page count, card size and order.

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
4. Write the name: find the real bar itself (flood fill from its middle, inside
   its dark outline) and paste it back with only its own shape, so the picture
   stays visible right up to the bar's edge. The flood fill gives the bar's size
   and its corner radius (it fits the radius to the rows' own curve); the mask
   is then a rounded rectangle of that size (`bar_shape()`). Following the
   flood fill's own edge instead left a ragged end that read as a cut-off bar.
   Wash the whole face of the bar with one clean column of it (a stretch with no
   letters on it), ends included, so the bar reads as one even piece. Then put
   the printed mana box back on top, from its own wall to the bar's right end:
   the join is that dark wall, so no straight cut shows between the name and the
   box, and the numbers keep the card's own font.
   `mana_box_left()` finds the wall (a dark line across most of the bar's
   height) and accepts it only when the box measures about 0.64 x bar height per
   symbol; otherwise the width comes from the mana cost. `clean_run()` picks the
   letters-free stretch by comparing a column with its own row's colour, never
   with its neighbour: on a textured bar every column looked like ink.
   Draw the new name in Beleren Bold, shrunk to fit before the box. Never rebuild
   the bar as a flat colour away from its own outline (ornate frames turn grey)
   and never paste a rectangle across the full card width: the official frame
   edge beside the bar comes with it and reads as a black block.
   On a light borderless card the flood fill runs out of the bar: a bar wider
   than 0.93 of the card is rejected and a rounded bar shape at the usual place
   (x 0.055-0.945, y 0.05-0.95 of the band) is used instead.
5. Full art style: picture over the whole card, real name bar, real mana box,
   real text box pasted back from `y = art_bottom + 6` down.
6. Rules text: a few real cards write their own name in the text ("Mana Crypt
deals 3 damage to you") or name their character in the flavour line. When the
   card number is in `data/text_fix.json`, the printed rules text is wiped with
   the colours of the box (the picture behind the box stays), and the same words
   are set again in MPlantin inside the real box, with the display name where
   the card speaks about itself. Mana symbols come from `assets/symbols/`
   (`scripts/mtg_symbols.py` fills that folder once). Words inside quotes are
   left alone: they talk about other creatures.
   A flavour line that names a person or a place of the original game (an
   attribution like "—Dasha, Orzhov priest", or a sentence about Avacyn) gives
   the original away just as the card name does. Those cards have an entry under
   `"flavor"`: either a new line, or an empty string to drop the printed one.
   Wipe the whole text area and set the rules again: an old flavour line under
   the new title still reads as the original card.
6b. Sagas: the chapters live in a narrow panel at the left, one box per chapter,
   each with a Roman numeral badge on the panel's edge. Find the panel (pale
   strip left of the picture) and its divider rows (rows whose background is
   darker than the rows above and below), then work one box at a time: wipe the
   letters inside that box only and set the chapter words again, so the badges,
   the dividers and the reminder line stay as printed. The chapter words are
   listed per card under `"saga"` in `data/text_fix.json`, because the printed
   wording is not the oracle wording (the printed card says "Urza's Saga gains",
   the oracle now says "This Saga gains").
7. Foot of the card: the printed collector number, artist and copyright belong
   to the original card, so the whole strip is washed with its own colour and
   only `<FRANCHISE> — <Character>` is set, in Gotham. The strip's top is found
   per column (the rules box above it ends in a curve), never above the last row
   of printed text, and the power/toughness box keeps its own rows. Two traps:
   - The wash colours come from the **printed** card, never from the finished
     one. In full art the picture lies under the foot, and a wash built from the
     picture leaves its bands behind the line, so the letters read as cut.
   - Every column is smoothed over 15 rows before its top is read: the strip's
     pale credits and the digits in the power box are thin and would otherwise
     look like the strip's edge. A column then starts below the power box, so
     the box keeps its face and its numbers.
   The power/toughness box belongs to the frame and is put back exactly as
   printed (`pt_box()`). The picture laid behind the text panel and the panel
   blend both run over the box's lower corner, so the wash alone cannot save it:
   the numbers came back cut in half. A column counts as part of the box when a
   good part of its rows inside the strip band is light; the box is then
   widened to its own face, and the search starts one band above the strip
   because the box hangs a little over it. The plain light-run test found no box
   on a dark frame, and a band that starts higher swallows the pale text box.
   The line is set in the middle of the strip, shrinks to stop short of the box,
   and is placed where the **whole** of it lies on the strip. A test of the first
   letter only still left the end of a long line on the pale frame. A column
   that reads the strip much lower than the card as a whole (`band_row()`) is a
   failed read, where a picture covers the strip, and is pulled back.
   A few frames print their credits in a box above the strip; `data/footer.json`
   gives those cards the row where the wash starts.
8. Check - `scripts/check_cards.py` tests every built card and exits 1 on a
   failure, naming the card and the reason: picture size and dpi, the
   power/toughness box unchanged from the printed card, the source line whole
   and inside the strip, and no printed flavour line that names the original.
   Run it after every build. It reads `report.json`, which the build writes next
   to the cards, for the source line's place.
9. Identity strip: small italic "based on <real card>" inside the art. It is
   drawn from `identity_plate()`, which returns the strip as its own layer. The
   studio cuts the art window out of the card it serves, so a strip painted into
   the card went away with the window: the line showed on the saved card but not
   on the page. The page draws the layer over the live picture instead.
   The foot strip has the same trap, and it is wider than the text panel: if the
   page's cut-out runs to the bottom of the panel it also removes the start of
   the source line, which then reads "E PIECE" instead of "ONE PIECE". The
   studio stops the cut at `foot_top` and leaves the built strip opaque.
   `geometry()` works out that row with the same `bottom_band()` /
   `strip_profile()` calls the builder uses.

Automatic style choice (`--style auto`): full art by default; window style when
the picture has a plain white edge, or when the frame has no rules text under the
art (Saga-type frames).

## Fonts

The fonts are proprietary and are **not** in this repo. Fetch them once:

```sh
mkdir -p assets/fonts
for f in beleren-b.ttf beleren-bsc.ttf mplantin-i.ttf gotham-medium.ttf; do
  curl -s -o "assets/fonts/$f" "https://cardconjurer.app/fonts/$f"
done
curl -s -o assets/fonts/mplantin.ttf \
  "https://github.com/AlexandreArpin/mtg-font/raw/refs/heads/master/fonts/Mplantin.ttf"
```

The `mplantin.ttf` on cardconjurer.app has a broken glyph table, so Pillow cannot
render it. The copy above works.

Beleren Bold is the real card title font. MPlantin is the rules text; MPlantin
Italic is the flavour line.
Gotham Medium is the collector line.

## Commands

```sh
python -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python scripts/fetch_variants.py --all --count 10 --wide   # pictures
.venv/bin/python scripts/pick_images.py 8800                         # pick
.venv/bin/python scripts/build_real_cards.py --all                   # build
.venv/bin/python scripts/check_cards.py                              # check
.venv/bin/python scripts/review_cards.py 8801                        # review
.venv/bin/python scripts/studio.py 8800                               # one site
.venv/bin/python scripts/impose.py                                   # print sheets
.venv/bin/python scripts/check_print.py                              # check sheets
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

- Card trim 63.5 x 88.9 mm (2.5 x 3.5 in), the real Magic card size. The built
  PNG is 745 x 1040 px; it is placed at the exact trim size, so the printer must
  not scale it.
- Bleed 0.5 mm of edge-extended picture. A larger bleed makes 3 x 3 too tight
  on Letter: 2 mm per side gives a 276 mm tall grid and only 1.7 mm to the edge.
- 9-up grid: 3 columns x 3 rows, 193.5 x 269.7 mm. Letter leaves 11.2 mm at the
  sides and 4.85 mm top/bottom; A4 leaves 8.25 mm and 13.65 mm.
- `impose.py` writes both papers, a combined PDF and one file per sheet. The
  last sheet has the remaining 1 card.
- Art window aspect inside a real frame is about 1.9-2.0, not 1.5.

See `TODO.md` for known problems and workarounds.

Repo: https://github.com/Thenewchicken55/custom-mtg-card-creator-skill
