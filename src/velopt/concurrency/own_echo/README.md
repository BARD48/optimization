# Recognise your own echo before asking a judge

`concurrency.own_echo`

## Problem

A system that sends a signal while it listens picks up its own output and takes it for new input.
Each false case costs an expensive recognition or judge call, and may interrupt the output.

## When to use it

- Sending and listening happen at the same time, and what is sent can come back.
- You can measure the level of both signals on one clock, in fixed frames.
- The echo comes back with one main delay, and the judge is worth sparing.

## Approach

An echo is a later, weaker copy of what was sent. Its levels rise and fall with those sent, and
nothing is left when the scaled copy is taken away. Only when both hold is the input dropped. In
all other cases, and when there is too little to compare, the judge decides as before.

## Baseline implementation

[baseline.py](baseline.py) asks the judge about every detection.

## Optimized implementation

[optimized.py](optimized.py), `EchoCheck`:

1. `sent` and `received` take one level for each frame into two rings.
2. `judge` computes the correlation of both series at each allowed delay and takes the best.
3. It needs enough paired frames and a sent series that varies; else the answer is `UNDECIDED`.
4. The echo's scale is the lower quarter of the ratios of received to sent level. Other input only
   adds, so it does not pull this scale up as it would pull up a mean.
5. Correlation alone misses input that starts in the last moment. So the last frames are checked
   one by one: several of them louder than the echo explains make it `OTHER`.

The delay found is returned and can be given as `near` to narrow the next search.

## Usage

```python
from velopt.concurrency import EchoCheck, EchoVerdict

sent = [(n * 7 % 11) / 11 for n in range(100)]
check = EchoCheck(floor=0.02)
for frame in range(100):
    check.sent(frame, sent[frame])
    check.received(frame, 0.4 * sent[frame - 6] if frame >= 6 else 0.0)
assert check.judge().verdict is EchoVerdict.ECHO
```

## Benchmark

```bash
velopt bench concurrency.own_echo --quick
```

Synthetic detections: echoes alone, voice alone, voice over echo at several strengths and constant
tones. Counted are judge calls and real inputs dropped; no input as strong as the echo or
stronger may be lost, weaker ones are only counted. The set without any echo shows the case where
the check spares nothing.

## Time complexity

O(window × delays) for one `judge`. Adding a frame is O(1).

## Space complexity

O(window + max_delay), fixed.

## Trade-offs

- A wrong `ECHO` loses real input, a wrong `OTHER` only costs one judge call. The defaults lean to
  the second; a higher `tolerance` or lower `match` spares more calls and loses more input.
- Without an echo, for example with headphones, it is pure cost.
- A narrowed search is cheaper. If the delay has changed, it answers `OTHER`, which is safe.

## Limitations

- **Input much weaker than the echo cannot be told from it** and is dropped with it. Levels alone
  do not say what a signal is.
- One delay and one scale. Strong reverberation, automatic gain control and distortion lower the
  correlation; then little is spared.
- Real input that happens to rise and fall with what is sent, such as somebody speaking along,
  can be taken for echo.
- The more delays are searched, the more likely an accidental match.
- The right `floor` is the caller's to set. Too low, noise in pauses counts as input; too high,
  quiet input vanishes into it.
- Levels must be linear amplitudes or energies, not decibels. `ValueError` for negative or
  non-finite levels. Frames older than the ring are ignored.
- The settings are in frames; choose them for your frame length. Not thread-safe.

## Tests

`tests/concurrency/own_echo` covers echoes at random delays and scales, voice alone and over an
echo at several strengths, too little evidence, constant and silent series, missing and late
frames, the narrowed search, the fixed memory and wrong settings.
