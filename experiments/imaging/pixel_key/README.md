# Cache key from pixels

`imaging.pixel_key` (experiment)

## Problem

A cache of image results is keyed by a hash of the file. The same picture, saved again by another
encoder or at another level, is another file, so the cache misses although the answer is known.

## When to use it

Rarely. It can pay off if the work behind the cache is far more expensive than decoding an image,
and the same pictures really do arrive again in other encodings.

## Approach

Hash what the file decodes to: size, mode and pixels.

## Baseline implementation

[baseline.py](baseline.py) hashes the file.

## Optimized implementation

[optimized.py](optimized.py) decodes the image and hashes mode, size and pixels. Palette images and
images with a transparent colour are first turned into the colours they show, because encoders are
free to renumber a palette.

## Usage

```python
import io

from PIL import Image

from experiments.imaging.pixel_key import pixel_key

keys = set()
for level in (1, 9):
    file = io.BytesIO()
    Image.linear_gradient("L").save(file, "PNG", compress_level=level)
    keys.add(pixel_key(file.getvalue()))
print(len(keys))  # 1
```

## Benchmark

```bash
velopt bench imaging.pixel_key --quick
```

Four pictures arrive three times each in different encodings. Both kinds of key are checked for the
one unforgivable mistake, the same key for two different pictures. Reported are the time and the
number of repeats found.

## Time complexity

O(file size) for the file's hash. O(width × height) for the pixels: decode, then hash.

## Space complexity

O(1) beyond the file for the baseline; all decoded pixels, about twice, here.

## Trade-offs

This is an experiment because **every look-up costs a full decode, also the ones that hit**. The
baseline does not decode at all. If one program writes all the files, fix its encoder settings
instead: the file's hash is then as good. A useful middle way is to look up the file's hash first
and the pixel key only after a miss.

## Limitations

- Only lossless copies match. A JPEG saved again has other pixels.
- An RGB and an RGBA file that look alike have different keys: the mode counts.
- Metadata is ignored. Two files that differ in resolution, colour profile or rotation note only
  get the same key; do not use it if the work behind the cache reads those.
- The size is not limited: check it before decoding files from outside.
- `OSError` from the library for data that does not decode. No state: safe in any thread.

## Tests

`tests/experiments/imaging/pixel_key` checks equal keys across levels, formats, filters and
palettes, different keys for one changed pixel, another size, mode or palette, and damaged data.
