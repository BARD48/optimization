# Check streamed text and release it with a short delay

`io.hold_back`

## Problem

A text is streamed to a reader, and something must never appear in it: a password, a card number,
a marker that is meant for the program. Checking the complete text delays every word until the
end. Checking each chunk misses whatever begins in one chunk and ends in the next.

## When to use it

- Text is produced slowly and shown while it arrives.
- What is forbidden has a known greatest length.

## Approach

A match of at most N characters that is not complete yet must start in the last N - 1 characters.
Everything before them can be released now.

## Baseline implementation

[baseline.py](baseline.py) collects the text, checks it at the end and releases it at once.

## Optimized implementation

[optimized.py](optimized.py), `HoldBack`:

1. `feed` appends the new piece to the characters held back and searches from the first of them.
2. A match counts when all the characters it could depend on have arrived. One that starts in the
   last N - 1 characters waits for the next piece, so a pattern that looks ahead decides rightly.
3. Everything before those characters is returned. As many released characters are remembered, so
   that a pattern can look back over the border.
4. A match raises `ForbiddenText`. No character of it was released; the clean text before it is in
   the exception.

The result is the same as a search in the whole text, for every way to cut it.

## Usage

```python
from velopt.io import ForbiddenText, HoldBack

check = HoldBack.for_terms(["secret-key"], ignore_case=True)
print(repr(check.feed("The value is Sec")), check.held)
try:
    check.feed("ret-Key, keep it.")
except ForbiddenText as error:
    print(error, repr(error.clean))
```

With a pattern, say how many characters it needs at most, including what it looks at around the
match:

```python
import re

from velopt.io import HoldBack

four_digits = HoldBack(re.compile(r"(?<!\d)\d{4}(?!\d)"), longest=6)
print(repr(four_digits.feed("In 12345 steps")), repr(four_digits.finish()))
```

## Benchmark

```bash
velopt bench io.hold_back --quick
```

Two texts arrive word by word, one with a forbidden number split over several chunks. Released
text and position must be equal. The largest number of characters held is reported: that is what a
reader waits for.

## Time complexity

O(n) for the text, plus up to 2 × N characters copied and searched again per piece.

## Space complexity

O(N + piece). The baseline holds the whole text.

## Trade-offs

- It does more work in total than one search at the end: one search per piece.
- What was released cannot be taken back. If the text as a whole must be judged (its sense, not a
  pattern), only the end will do.
- A check that needs whole statements can release the text statement by statement instead: each
  complete one after it passed, and everything from the first failure on held. A reader that can
  only append then needs an agreed way to get the corrected end.
- A long `longest` delays more. Checks of very different lengths are better split: a long one
  dictates the delay for all.

## Limitations

- **`longest` is a promise.** A match that needs more characters can slip through. A pattern with
  `*` or `+` has no greatest length; use counted repeats such as `\d{4,19}`.
- Characters are compared as they come. Look-alikes, other normal forms and inserted invisible
  characters are not recognised; normalise the text first.
- With `^`, `\b` or `\Z` count one more character on that side, with `$` two, because it also
  matches before a last line end.
- `ForbiddenText` (a `ValueError`) ends the object; `RuntimeError` when it is used after that or
  after `finish`. `ValueError` for an empty term or a pattern that matches the empty text.
- It never waits, so it fits sync and async code. One object per text; not safe for threads.

## Tests

`tests/io/hold_back` compares with a search in the whole text for every cut in two and for random
cuts, with literal terms and with patterns that look ahead and back, checks that no character of a
match is ever released, and that never more than N - 1 characters are held.
