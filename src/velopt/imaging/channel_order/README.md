# Red and blue swapped with slices

`imaging.channel_order`

## Problem

Many renderers and cameras deliver pixels as blue, green, red. A file format or a model wants red
first. Exchanging two bytes per pixel in a Python loop is very slow, and going through an image
object needs a library and more copies.

## When to use it

- You hold raw 8 bit pixels with 3 or 4 bytes each, and need the other order.
- You want no imaging library for this one step, or the rows have padding that must survive.

If the renderer can deliver the right order itself, ask it to: see
`documents.native_channel_order`.

## Approach

All red bytes lie a fixed step apart, and so do all blue ones. Move each channel as a whole.

## Baseline implementation

[baseline.py](baseline.py) has the two usual ways: an image object that reads the bytes as BGR and
gives them back as RGB, and a loop over the pixels.

## Optimized implementation

[optimized.py](optimized.py) copies the buffer into a `bytearray` and exchanges the channels with
two extended slice assignments. If the rows have padding, it does so row by row, so that padding is
never mistaken for a pixel. The sizes are checked first.

## Usage

```python
from velopt.imaging import swap_red_blue

blue, green = bytes([255, 0, 0]), bytes([0, 255, 0])
rgb = swap_red_blue(blue + green, width=2, height=1)
print(list(rgb))  # [0, 0, 255, 0, 255, 0]
```

With four channels the last byte stays where it is: `swap_red_blue(data, w, h, 4, stride=stride)`.

## Benchmark

```bash
velopt bench imaging.channel_order --quick
```

It swaps a packed BGR page and a BGRA page with padded rows, through an image object, with a loop,
and with slices. The pixels are compared before anything is timed.

## Time complexity

O(width × height) for all three; they differ in what runs per pixel.

## Space complexity

One copy of the buffer (the result) and one channel, or one row, at a time. The image object holds
a further copy of all pixels.

## Trade-offs

- The gain is over the loop. **An image library that reads BGR directly is about as fast**, and can be
  faster for small images with padded rows. What the slices save there is the library itself and a
  second copy in memory, not time. If you need an image object anyway, let the library read the
  bytes as BGR and skip this step.
- With numpy already in the program, `array[..., ::-1]` gives a view without any copy.
- Very narrow rows with padding cost one round of the loop per row.

## Limitations

- 8 bits per channel, colour bytes first: BGR, RGB, BGRA, RGBA, BGRx. Not ARGB.
- `ValueError` for other channel counts, sizes below 1, a stride shorter than a row, or a buffer of
  the wrong length.
- The input is not changed. No state: safe to call from any number of threads.

## Tests

`tests/imaging/channel_order` compares with the loop and with the library on random pixels, for 3
and 4 channels, odd sizes, padded rows and a last row without padding, and checks that padding and
input stay as they were, and the errors.
