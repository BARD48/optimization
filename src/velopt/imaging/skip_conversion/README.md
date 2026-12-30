# Conversion only when needed

`imaging.skip_conversion`

## Problem

`image.convert("RGB")` is written in front of every step that needs RGB. If the image is RGB
already, the library still returns a full copy, so a pipeline of several careful steps copies every
page several times.

## When to use it

- Functions that need one mode and receive images from several places.
- Pages that nearly always are in the right mode already.

## Approach

Look at the mode first and hand the image through when it fits.

## Baseline implementation

[baseline.py](baseline.py) calls `convert` every time.

## Optimized implementation

[optimized.py](optimized.py) returns the same object if the mode matches, after loading it, so that
a file opened lazily may be closed afterwards. Otherwise it calls the library's `convert`, which
knows how to treat palettes, transparent colours and alpha.

## Usage

```python
from PIL import Image

from velopt.imaging import ensure_mode

page = Image.new("RGB", (640, 480), "white")
print(ensure_mode(page, "RGB") is page)  # True: nothing was copied
print(ensure_mode(page, "L") is page)  # False: this is a new image
```

## Benchmark

```bash
velopt bench imaging.skip_conversion --quick
```

Three RGB pages and a grey one pass through three steps that each want RGB. The final pixels are
compared first. Besides the time, the number of new images is reported.

## Time complexity

O(1) if the mode matches, O(width × height) if not. The baseline is O(width × height) every time.

## Space complexity

Nothing if the mode matches, one new image if not.

## Trade-offs

- **The result can be the argument itself.** The baseline always returned a separate image. Code
  that draws on the result, or closes it, now changes the original. Copy there on purpose.
- Nothing is gained if every image has to be converted anyway.

## Limitations

- Alpha is dropped, not blended, when the target mode has none; what lay under transparent pixels
  becomes visible. That is what `convert` does too. Blend onto a background first if it matters.
- `ValueError` from the library for a mode that does not exist.
- As the object may be shared, threads that receive it must only read it.

## Tests

`tests/imaging/skip_conversion` checks that the same object comes back when the mode fits, that all
other cases equal the library's conversion, including palettes, transparent colours and alpha, that
a file may be closed afterwards, and an unknown mode.
