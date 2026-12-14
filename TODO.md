# Known issues and workarounds

Problems hit while building a real 100-card deck, and what to do about them.

## Card building

**Left-over letters from the old card name** (seen on promo frames whose old name
runs under the mana box, e.g. a Buy-a-Box card).
- Fixed: the inside of the bar is washed up to the printed mana box, and the box
  itself is copied with the bar, so its outline and its numbers stay as printed.
- Where the old name ends cannot be found from the pixels (a shaded bar, a letter
  stroke and a mana symbol all give flat or sharp columns in turn), and measuring
  the old name in Beleren is off by up to 90 px, because Wizards sets the title in
  a size we do not know: the tail of "...Grand Cenobite" still came back.
  So the wash does not look for the name at all: it stops at the mana box, whose
  left wall is a dark line across most of the bar's height, and the reading is
  kept only if the box measures about 0.64 x bar height per symbol.

**The rules text still says the old card name.** On 35 of 100 cards the printed
text writes the card's own name ("Mana Crypt deals 3 damage to you", "Sacrifice
Scalding Tarn"), and on card 81 the flavour line names Avacyn. Under the new
title that reads wrong.
- Fixed for 35 cards: `data/text_fix.json` lists them. The builder wipes the
  printed text with the colours of the box and sets the same words again in
  MPlantin, with the display name where the card speaks about itself. The box is
  cleaned by finding the dark letters and painting only those pixels with the
  colour of the box around them; a plain median filter or a rank filter both
  left ghosts of the old text.
- Card 12 (Urza's Saga) said "Urza's Saga gains" in two of its three chapter
  boxes. The Saga frame draws the chapters in a narrow panel with a Roman-numeral
  badge per box, so the normal text pass does not fit it.
  Fixed: each chapter box is wiped on its own and set again with the display
  name, so the badges, the dividers and the reminder line stay as printed. The
  chapter words are in `data/text_fix.json` under `"saga"`.
  Note: the printed card says "Urza's Saga gains", the current oracle text says
  "This Saga gains"; we keep the printed wording and only put the new name in it.
- Text inside quotes is never changed, because it talks about other creatures
  (Soulbond reminder text, "Exile this creature").

**MPlantin from cardconjurer will not render.** `assets/fonts/mplantin.ttf` from
cardconjurer.app has a broken glyph table: Pillow raises `OSError: invalid
reference` on `textlength` and `draw.text`. `mplantin-i.ttf` from the same place
is fine.
- Fixed: take MPlantin from the `AlexandreArpin/mtg-font` repo instead (see
  SKILL.md). Subsetting or re-saving the cardconjurer file does not help.

**The first letters of the source line sat on the frame.** Where a frame dips
into the foot strip at the left, the line began at a fixed margin and its first
glyphs fell on the pale frame, so they looked cut off.
- Fixed: the whole line is placed where its own span of columns is strip, not
  just its first letter: a first-letter test left the end of a long line on the
  pale frame.
- A column that reports the strip far lower than the card as a whole is a failed
  read (a full-art card has a picture over the strip, with no pale text box
  above it to mark the edge). `band_row()` reads the strip's row across the
  width, and those columns are pulled back to it.

**Half the power/toughness numbers were washed away.** The box overlaps the
lower right corner of the text box, so the picture behind the panel and the
panel blend ran over it, and the wash then covered the rest: the digits came
back cut in half, or blended into the art.
- Fixed: the printed box is put back on top, exactly as printed, before the foot
  is set (`pt_box()`), and the wash is masked out over it.
- The old box finder wanted a solid run of 26 light rows, which a box with
  digits in it never has: on dark frames it found nothing at all. A column
  counts now when a good part of its rows in the strip band is light, measured
  against the strip's own grey; the box is then widened to its own face.
- The search starts one band above the strip (the box hangs over it), but not
  higher: a taller band swallows the pale text box next to the box and then no
  group has the box's width.

**A printed flavour line named the original card's world.** Card 90 read
"—Dasha, Orzhov priest" under "Nami", and fifteen more cards had attributions
or sentences about Magic characters and places (Talrand, Thalia, Gavi, Kamahl,
Zamelen, Queen Marchesa, Avacyn, Argoth, Jace).
- Fixed: those cards are listed under `"flavor"` in `data/text_fix.json`. A
  short line keeps its quote and drops the attribution; a line that names the
  original in its words is dropped, with `""`.
- Card 90 keeps no flavour: with a line under the rules the text did not fit the
  58 % split and ran over it, so the rules take the whole box there.
- `scripts/check_cards.py` now fails on a printed flavour line that names the
  card or carries an attribution, so this cannot slip through again.

**The collector/artist line at the foot of the card stays.** The printed foot
carries the set code, the artist and a copyright line that belong to the original
card, so a proxy reads wrong there. Pasting a cover over the whole strip left a
lighter rectangle, and cropping it was not possible: the rules box above ends in a
curve, so one flat rectangle either cuts the last line of text or leaves the
credits at the top.
- Fixed: the strip's top edge is found per column (a column is in the strip when
  most rows below are dark), smoothed over 15 rows so pale credits and power-box
  digits do not look like the edge, never lifted above the last row of printed
  text, and the plate is washed with the strip's own colour read from the printed
  card. Only `<FRANCHISE> — <Character>` is set.
- The wash must never take its colours from the finished card: in full art the
  picture sits under the foot and its light bands came back behind the line, so
  the tops of the letters looked cut off.
- The power box **does** need its own rows kept: see "Half the power/toughness
  numbers were washed away" above. `pt_box()` puts the printed box back and the
  wash is masked out over it, so the profile no longer has to be right there.
- Two frames keep their credits in a box above the strip (`Spirit World`, `The
  Boarding House`); `data/footer.json` gives those cards the row where the wash
  starts.

**A Saga's chapters sit in their own narrow panel.** `rules_text.text_area()`
looks for a full-width rules box, so a Saga gets the wrong box and the badges
land under the new text.
- Fixed: `draw_saga_text()` finds the panel and its dividers and works one
  chapter box at a time (see SKILL.md step 6b).

**Mana numbers in a second font, and a box that runs over the bar.** The drawn
box took its numbers from the Scryfall symbol PNGs, whose digits are not the
card's, and its plaque was taller than the printed box.
- Fixed: the box is no longer drawn. The whole face of the bar is laid with one
  clean column of it, then the printed box is put back on top from its own wall
  to the bar's right end. The join is the box's dark wall, so no straight cut
  shows between the name and the box, and the numbers keep the card's own font.
- The name is cut off with no fade: a 10 px fade before the box left the last
  stroke of a long old name standing ("Planet Express Ship" kept a cut-off "e").
- Tried and dropped: blending the fill between two clean columns, pulling its
  tone towards the bar at the wall (both made the bar darker at one end, and on
  `Boros` and `Dracula` the name sank into it), and repeating a clean block of
  the bar's texture (a tick on the block came back every 30 px).
- Tried and dropped: erasing only the letters of the old name (`erase_text_rows`)
  kept the bar's texture but left ghosts of the letters on it; a per-pixel "paste
  only what differs" filter speckled the bar.

**Black block at the top right of the card.** The old title pass stretched a fill
across the full card width and pasted the official band from `0.745 x width`, so
the official frame edge (luminance ~15) came along and read as a black overlay.
- Fixed: the bar is found by flood fill inside its own dark outline and pasted
  with that shape only; nothing outside the bar is touched.

**Art window not found** (Saga-style tall windows, alt frames).
- Workaround: the search has a portrait branch. If it still fails, the match
  score is high: set the window by hand or skip that card.
- Never keep a card whose score is above about 8; the art will sit over the rules
  text.

**Full art hid the bottom of the picture.** The first version filled the whole
card with the picture and then pasted the original text box back, opaque, over
the bottom 45 %. It looked like the picture was cut off at the box.
- Fixed: the picture now runs under the whole card and the box is an inset panel
  on top of it, with soft corners, so the art shows around it and a little
  through it.

**Panel corners swapped.** `text_panel()` returns `left, top, right, bottom`.
Unpacking it as `px0, px1, py0, py1` gives an empty crop and the panel silently
disappears. Check the order when you touch it.

**The picture will not move up or down.** A picture that is wider than the card
fills the card's height exactly, so there is no room above or below: turning the
crop window moves the picture sideways only. This is correct, not a bug.
- Zoom in (slider) to free up vertical room: at 1.2 the picture is 20 % taller
  than the card, so it can move up and down.
- The studio shows the room in pixels under the card, and says when there is none.

**The preview did not match the printed card.** The page started every card at a
fixed position while the builder centred the picture by energy.
- Fixed: `/geom` now returns the position the builder really used, worked out with
  the same `energy_offset` call.

**Picture is cut badly / arm or eye fills the frame.** Wide wallpapers lose about
60 % of their width when they fill a tall card.
- `{"fit": "extend"}` and `{"fit": "contain"}` in `data/framing.json` show the
  whole picture, but they leave blurred bands on the card. On a full-art card
  this reads as a grey empty stripe and looks wrong. Tried and rejected.
- Use `scripts/crop_cards.py` (port 8802): drag and zoom the picture inside the
  card, save, the card rebuilds. This is the answer.
- Or pick another picture.

**Plain white background pictures** look like a blank card when they cover the
whole card.
- Workaround: automatic style choice sends pictures with a plain light edge to
  window style.

**The first letters of the source line were missing on the studio page.** Card 1
read "E PIECE — Monkey D. Luffy" instead of "ONE PIECE — ...": the printed card
was complete, but the page cut a full-width hole from below the title bar to the
bottom of the text panel so the live picture could show through. The foot strip
runs wider than the text panel, so the hole took the start of the source line
with it and the page showed only the picture there.
- Fixed: the page cuts the picture area down to the foot strip, not through it,
  and keeps the strip as it was built (`geometry()` stores `foot_top`; the
  overlay uses it). The text panel still lets the picture through above that
  row.
- The overlay cache name now includes `foot_top`, so an old cached cut-out
  cannot survive a change to the strip geometry.

**The "based on <card>" strip was missing on the studio page.** It sat on the
saved card but not in the browser.
- Cause: the page serves the card with the art area cut out, so the picture can
  be dragged behind it. The strip lives in the art area, so it went away with
  the cut-out.
- Fixed: the strip is drawn as its own layer (`identity_plate()`) and the page
  puts that layer over the live picture. For full art the strip sits just above
  the text panel, so the layer uses the panel's top row.

**Duplicate characters** slip in when many cards are edited (two "Nico Robin"
cards). Check `data/cards.json` for repeated `display_name` after every batch of
edits.

## Pictures

**Image search returns the wrong show.** "Vampire Killer Castlevania" returned
the Buffy series.
- Workaround: set `search_query` on that card, e.g.
  "Castlevania Vampire Killer whip".

**Image search returns logos, posters, toys, product photos.** Common with
places and items (ships, vehicles, relics).
- Workaround: `--wide` (four queries per card), `--count 10`, and let the user
  pick. Links from fandom and wikipedia are scored higher; shop domains are
  filtered out.

**No good picture exists** for a concept.
- Workaround: change the concept. Items and vehicles are the worst offenders
  (sword, whip, car, cube, spellbook). Characters work better than objects.

## Tooling

**Card Conjurer could not be automated.** It imports a real card by name, but
the art step ignores synthetic input: a local URL, a `data:` URI, a public https
URL and a real paste were all ignored.
- Workaround: do not drive the site. Composite onto the official PNG instead.

**Python 3.9 venv.** `reportlab` must be `< 4` (4 needs 3.10+). There is no numpy
and no `requests`. Use `urllib`.
- `PIL.resize` needs `(w, h)` as one tuple; passing `(w), h` raises
  "Unknown resampling filter".

**Scryfall.** Use `POST /cards/collection` for bulk (75 per call) or
`GET /cards/named?exact=...` with `%20` for spaces. A `+` in the query returns
HTTP 400. Send a User-Agent header.

**Fonts are proprietary.** They are not in this repo. Fetch them from
`cardconjurer.app/fonts/` at setup time (see SKILL.md). `beleren-b.ttf` is the
real title font; `mplantin.ttf` is the rules font.

**Long runs.** One card takes about 1.5 s (0.6 s of that is the art window
search). A 100-card build is about 3 minutes; a 33-card picture search with 10
pictures each is 5-10 minutes. Run both in the background and read the log.

## Printing

**The old `impose.py` did not print the cards we built.** It imported
`render_cards.py`, the early synthetic renderer, and drew its own frames, so the
print sheets ignored the finished `out/cards_real/*.png`. It also used a 63 x 88
mm trim and a 2 mm bleed, which is not the real card size and left only 1.7 mm
to the edge of Letter.
- Fixed: `impose.py` now places the finished PNGs. Cards are exactly
  63.5 x 88.9 mm (2.5 x 3.5 in), with 0.5 mm of edge-extended bleed and dashed
  trim lines. It writes Letter and A4, combined and per-sheet.
- `check_print.py` catches the old failure: it reads the PDF back, checks page
  size and page count, measures every placed card, checks the edge margin, and
  matches each picture to its card number so a wrong page or order fails.

- Trim 63.5 x 88.9 mm, bleed 0.5 mm. A 2 mm bleed only just fails the 3 x 3
  Letter height (276 mm grid, 1.7 mm margin); 3 mm is worse.
- Print at 100 %, "actual size", no scaling. Check one page before printing all.
- The source cards are 745 x 1040 px, so at the real trim they print at about
  298 DPI. That is intentional: never upscale the file to fill the paper.
- Dark full-art cards soak ink and warp the paper. Use a good printer or a print
  shop for those.
- The PDF corners are square. Use a 3.5 mm (1/8 in) corner rounder on the cut
  cards if you want the rounded Magic shape.

## Checks

**The page is not the printed card.** `check_cards.py` reads the built PNG only,
so it cannot see a bad cut in the studio's overlay. After changing `overlay()`,
look at the foot strip on the page: its alpha must be 255 from `foot_top` to the
bottom edge (the source line runs the full width). The same goes for any other
layer the page cuts out to show the live picture.

**Every build is checked.** `scripts/check_cards.py` tests all 100 pictures and
exits 1 on a failure, naming the card and the reason: size and dpi, the
power/toughness box unchanged from the printed card, the source line whole and
inside the strip, and no printed flavour line that names the original. The
build writes `report.json` beside the cards with the source line's place.

**Every print PDF is checked.** `scripts/check_print.py` reads both deck PDFs
back and exits 1 on a wrong paper size, a missing page, a card that is not
exactly 63.5 x 88.9 mm, a card too close to the paper edge, or a picture that
does not match the expected card number. Run it after `impose.py` and before
printing.
- The source line test compares the row above the letters with the same row at
  the right of the card, so a strip that fades from brown to black is not taken
  for a pale frame.

## Before we call it done

**Put the whole deck in the README.** When the last card is right, add the
rendered deck to `README.md`: one picture of all 100 cards, from
`out/preview/real-cards-all.jpg`. Put it near the top, under the first lines,
with one short line that says what it shows. Keep the file small enough to load
fast (the 3720 x 5200 sheet is about 5 MB; make a smaller copy for the README and
keep the big one in `out/preview/`).
