# Even out bursts for a reader

`io.paced_reveal`

## Problem

Text arrives in large irregular pieces. The view stands still and then jumps, and the reader loses
the place.

## When to use it

- A person reads along while the text arrives.
- Pieces are large and their distances uneven: network batches, recogniser results, tool output.
- The view can be updated in small steps.

## Approach

Show each piece gradually over about the time that passed since the piece before, within a lowest
and a highest speed. When the display falls behind, it speeds up. At the end of the input the rest
is shown within a bounded time.

## Baseline implementation

[baseline.py](baseline.py) shows each piece when it arrives.

## Optimized implementation

[optimized.py](optimized.py), `PacedReveal`, a state machine:

1. `push` appends a piece and sets the speed from the backlog and the time since the last piece.
2. `take` returns what the time since the last call has earned, cut only between characters as a
   reader sees them.
3. `correct` replaces the received text. A change to what was not shown is silent; a change to shown
   text is reported with the length that stays.
4. `end` lets the rest out within `finish_within` seconds.

## Usage

```python
from velopt.io import PacedReveal

reveal = PacedReveal()
reveal.push("Words that came in one large piece.", now=0.0)
first = reveal.take(0.1)
reveal.end(0.1)
assert first + reveal.take(1.0) == "Words that came in one large piece."
```

Call `take` from a timer or once for each frame while `pending` is not zero.

## Benchmark

```bash
velopt bench io.paced_reveal --quick
```

Pieces in simulated time, viewed frame by frame. Showing at once and pacing are compared by the
longest standstill, the largest jump and the added delay. The final text must be equal. For input
that is already steady there is nothing to even out.

## Time complexity

`push` appends to one string, which can copy it: O(n) at worst. `take` is O(characters returned)
plus a walk back over one combined character. `correct` is O(n).

## Space complexity

O(n): the whole text is kept.

## Trade-offs

- The reader sees the text later than it arrived. That is the price of evenness.
- A pause in the input longer than the spread of the last piece still shows as a standstill. The
  next piece cannot be foreseen.
- A highest speed and no lasting delay exclude each other when input stays faster than that speed.
  Here the delay wins: the speed rises so that the backlog takes at most `max_lag`.
- `coalesced_updates` and `coalesced_writes` do the opposite, for a machine: fewer, larger writes.
  `hold_back` delays text to check it, not to pace it.

## Limitations

- What counts as one character is a simplified form of the Unicode rules: marks, joiners, variation
  selectors, skin tones, flags, Hangul jamo, line ends and virama syllables. Some scripts have more.
- The last character is held for `settle` seconds. A mark that arrives later than that is added to
  a character already shown.
- Positions are Python code points. A view that counts in UTF-16 units must convert them.
- Markup is text to it: a half shown tag or table is possible.
- One object for one text, not thread-safe.

## Tests

`tests/io/paced_reveal` checks every cut against texts built from known characters, the prefix
property over random pieces and corrections, the speeds, the lag under a flood and the bounded end.
