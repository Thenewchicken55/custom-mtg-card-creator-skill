# Known issues and workarounds

Problems hit while building a real 100-card deck, and what to do about them.

## Card building

**Left-over letters from the old card name** (seen on promo frames whose old name
runs under the mana box, e.g. a Buy-a-Box card). The name cover stops at
`0.71 x width` and the mana box is pasted back from there, so a last letter can
survive.
- Workaround: accept it, or raise the paste start to `0.75 x width` on that card
  only. A `clean_strip` pass that erases pixels far from the bar colour exists in
  the history but it also eats the mana box edge.

**Visible rectangle around the mana box.** Pasting the real box back puts its
background over the new bar fill.
- Workaround: paste with a feathered mask (6 px fade on the left edge). A
  per-pixel "paste only what differs" filter removes the seam but speckles the
  bar; it was worse.

**Art window not found** (Saga-style tall windows, alt frames).
- Workaround: the search has a portrait branch. If it still fails, the match
  score is high: set the window by hand or skip that card.
- Never keep a card whose score is above about 8; the art will sit over the rules
  text.

**Picture is cut badly / arm or eye fills the frame.** Wide wallpapers lose about
60 % of their width when they fill a tall card.
- Workaround 1: `data/framing.json` with `{"fit": "extend"}` shows the whole
  picture with soft blurred bands above and below. Best general answer.
- Workaround 2: `{"fit": "contain"}` shows the whole picture on a darkened copy.
- Workaround 3: `{"zoom": 0.9, "x": 0.5, "y": 0.4}` to nudge one card.
- Still open: automatic subject finding uses edge energy with a pull to the
  middle. It is right most of the time and wrong on busy backgrounds. A manual
  crop page (drag and zoom inside a card shape) is the planned fix.

**Plain white background pictures** look like a blank card when they cover the
whole card.
- Workaround: automatic style choice sends pictures with a plain light edge to
  window style.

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

- Trim 63 x 88 mm, bleed 2 mm. 3 mm does not fit 9-up Letter.
- Print at 100 %, "actual size", no scaling. Check one page before printing all.
- Dark full-art cards soak ink and warp the paper. Use a good printer or a print
  shop for those.
