# Compression level from a trial

`imaging.compression_level`

## Problem

The highest compression level is often set by habit. It always costs the most time, but what it
saves depends on the picture: text repeats itself and shrinks further, scanner noise does not.

## When to use it

- Many similar pages are compressed, and one decision serves them all.
- You can say what a byte is worth: a slow link or paid storage on one side, CPU on the other.

## Approach

Compress a few rows at some levels, note size and time, and take the level with the best balance.
"Best" is one number you choose: how many bytes one second of work must save.

## Baseline implementation

[baseline.py](baseline.py) returns level 9 without looking.

## Optimized implementation

[optimized.py](optimized.py) has three parts, each usable alone:

1. `sample_rows` takes a few bands of neighbouring rows, spread over the page. Neighbours stay
   together because zlib finds its matches in the rows just above.
2. `choose_level` compresses the sample at each level and times it. The best of two runs counts, to
   take out some of the noise.
3. `pick_level` is a pure function over the trials: size plus seconds × `worth`, smallest total
   wins, and between equals the lower level.

## Usage

```python
import zlib

from velopt.imaging import choose_level, sample_rows

width, height = 300, 200
pixels = bytes((x // 9 * y // 7) % 256 for y in range(height) for x in range(width))
level = choose_level(sample_rows(pixels, width, height), worth=2_000_000)
print(level, len(zlib.compress(pixels, level)))
```

| Argument | Meaning |
|---|---|
| `levels` | the levels to try, each from 1 to 9 |
| `worth` | bytes one second must save; higher favours speed, lower favours size |
| `repeats` | runs per level, the fastest counts |
| `timer` | the clock; inject one to get the same answer every time |

## Benchmark

```bash
velopt bench imaging.compression_level --quick
```

Batches of text, scanned and photographic pages are written as PNG at level 9, and at the level
chosen on the first page of each batch, with two values of `worth`. The trials are part of the
measured time. The rows inside every file are compared first; level and size are reported.

## Time complexity

The trials cost O(sample × levels × repeats), whatever the height of the page. The compression
itself stays O(pixels), with the constant of the chosen level.

## Space complexity

A copy of the sampled rows and one compressed copy of them.

## Trade-offs

- For a single small page the trials cost more than they save. Choose once per batch, or once per
  kind of page at the start of the program.
- A sample can miss a photograph in the middle of a text page. The file is then larger than it had
  to be, never wrong.
- If the size alone matters, use the highest level and skip all of this.

## Limitations

- The answer rests on measured time: on a busy machine, or when two levels are close, it can differ
  from run to run. Inject `timer`, or call `pick_level` with your own trials, where that matters.
- It speaks for zlib as Python uses it here. A library with another zlib has other costs.
- `ValueError` for an empty sample, no levels, a level outside 1 to 9, or a buffer too short.
- The functions keep no state and can be called from several threads; heavy load on the other
  threads disturbs the timing.

## Tests

`tests/imaging/compression_level` checks the pure choice against made-up costs, that it follows
`worth` in the right direction, ties, the sample's rows, padding and size, the injected timer, the
bounds, and that every level gives the same pixels back.
