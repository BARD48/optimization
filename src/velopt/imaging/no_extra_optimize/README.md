# PNG without the "optimize" switch

`imaging.no_extra_optimize`

## Problem

Image libraries offer an `optimize` switch for PNG, and it is often left on for every page. It makes
the encoder search with its strongest setting and ignore the level that was asked for. The pixels
do not get better, because PNG is lossless. Only a small part of the file size is at stake.

## When to use it

- Pages are written once and read a few times: previews, input for another step, a cache.
- Encoding shows up in the CPU time of the service.

## Approach

Ask for an ordinary compression level and leave the search out.

## Baseline implementation

[baseline.py](baseline.py) saves with `optimize=True`.

## Optimized implementation

[optimized.py](optimized.py) saves with `optimize=False` and an explicit `compress_level`, 6 unless
told otherwise. Everything else is the library's own encoder, so palettes, transparency and colour
profiles are handled as before.

## Usage

```python
from PIL import Image

from velopt.imaging import save_png

page = Image.new("RGB", (640, 480), "white")
data = save_png(page)
print(len(data), data[:4])
```

## Benchmark

```bash
velopt bench imaging.no_extra_optimize --quick
```

It compares the switch with levels 6 and 3 on a text page, a scanned page and a photograph. Every
file is opened again and its pixels are compared before anything is timed. The file sizes are
reported for each kind of page, because the trade is a different one for each.

## Time complexity

O(width × height) both ways. The strongest setting follows far longer chains of earlier matches for
each position, so its constant is much larger.

## Space complexity

The finished file and the encoder's fixed window, both ways.

## Trade-offs

- The file grows a little. If it is written once and sent out very many times, the search can be
  worth its price: do it once, where the file is published.
- For palette images the switch also drops unused colours. This module does not.
- If speed matters far more than size, go lower than 6, or look at `imaging.direct_png` when the
  pixels are still a raw buffer.

## Limitations

- Same pixels, not the same bytes.
- `ValueError` for a level outside 0 to 9; `OSError` from the library for a mode PNG cannot hold.
- The resolution (DPI) is not written, as with a plain `save`.
- Different images may be saved from several threads; one image must not be changed meanwhile.

## Tests

`tests/imaging/no_extra_optimize` compares the pixels of both files for all modes PNG can hold,
checks transparency, palette and colour profile, that the level is really applied, one-pixel
images, and the errors.
