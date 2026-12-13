# Fonts

The Magic fonts are proprietary and are not in this repo.

Fetch them once from the Card Conjurer site:

```sh
for f in beleren-b.ttf beleren-bsc.ttf mplantin.ttf mplantin-i.ttf gotham-medium.ttf; do
  curl -s -o "assets/fonts/$f" "https://cardconjurer.app/fonts/$f"
done
```

- `beleren-b.ttf` - Beleren Bold, the real card title font
- `beleren-bsc.ttf` - Beleren small caps
- `mplantin.ttf` / `mplantin-i.ttf` - MPlantin, rules text and the italic strip
- `gotham-medium.ttf` - the small collector line at the bottom

Check that they load:

```sh
.venv/bin/python -c "from PIL import ImageFont; print(ImageFont.truetype('assets/fonts/beleren-b.ttf', 30).getname())"
```
