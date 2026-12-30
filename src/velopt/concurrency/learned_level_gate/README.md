# A gate that learns the level of the main source

`concurrency.learned_level_gate`

## Problem

An input that is always open takes weak background sources for the real one, and each of them
starts expensive work. A fixed threshold fits one device and one place.

## When to use it

- Frames with a level arrive one after the other, and there is one main source that is usually
  louder than the rest.
- A false start costs much, and a few frames of delay at a start cost little.
- The level of the main source is not known in advance.

## Approach

Learn the noise floor from quiet frames and the usual level of the main source from what was
accepted. Hold the first frames of a new onset. If it stays clearly below the usual level, drop it;
otherwise pass it on with the held frames.

## Baseline implementation

[baseline.py](baseline.py) passes what is above a fixed threshold, and a short tail.

## Optimized implementation

[optimized.py](optimized.py), `LevelGate`:

1. `push(level, payload)` returns the payloads that pass now: none, one, or a held beginning.
2. Until enough runs have been measured, everything passes.
3. An onset is accepted at `confirm` strong frames, so that a single click does not open the gate.
   Else it is rejected after `hold` frames or at the first quiet one.
4. The usual level is a median of measurements, each limited to a step from the present level, so
   one very loud event cannot shut out normal input.
5. After every `patience` rejections in a row the usual level falls by the factor `fall`.

The delay is at most `hold - 1` frames. Frames come out in order, each once; all others are counted
in `counts.dropped`.

## Usage

```python
from velopt.concurrency import LevelGate

gate = LevelGate(quiet=0.03, hang=2, learn=1)
for level in [0.6] * 5 + [0.01] * 3:
    gate.push(level, level)
assert [gate.push(0.1, "faint") for _ in range(8)] == [[]] * 8
assert gate.push(0.01, "") == [] and gate.counts.rejected == 1
assert [gate.push(0.5, n) for n in range(3)] == [[], [], [0, 1, 2]]
```

## Benchmark

```bash
velopt bench concurrency.learned_level_gate --quick
```

Synthetic sequences of utterances with soft starts, weak background bursts and pauses, after a
warm-up. A low and a high fixed threshold and the learned level are compared by frames of the main
source lost, background runs let through and the greatest delay. One set changes to a weaker main
source that is hardly louder than the background, where background gets through again; one has no
background, where holding brings nothing and only delays.

## Time complexity

O(1) per frame, plus sorting at most `measure` levels once in that many frames and `history` levels
for each frame.

## Space complexity

O(hold + measure + history), fixed.

## Trade-offs

- Every accepted onset is late by a few frames. With one source and no background, a fixed low
  threshold does the same job without delay.
- Each frame takes several times the work of the one comparison that a fixed threshold needs.
- A source that becomes much weaker loses its first runs, until the level has fallen.
- A lower `keep` and a quicker `fall` shut out less and let more background through.

## Limitations

- **A weak source and background cannot be told apart by level.** If only background is heard for
  long, the level falls until the background passes. A loud background passes anyway.
- Everything passes during the warm-up, and what is learned then is believed: if the warm-up hears
  only background, that is the level until louder input raises it step by step.
- Input that is softer than `keep` times the usual level for more than `hold` frames at its start
  loses that start.
- The noise floor is learned only from quiet frames. It does not follow noise that rises above the
  quiet threshold at once; such noise is rejected like background.
- Levels must be linear, not decibels. `ValueError` for negative or non-finite ones and for wrong
  settings. The frame counts depend on your frame length. Not thread-safe.

## Tests

`tests/concurrency/learned_level_gate` covers the warm-up, held beginnings and their bound, clicks,
the loud event, the fall for a weaker source, long rejected runs, the noise floor, random input
with order and counting of every frame, fixed memory, the end of input and wrong settings.
