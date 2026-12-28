# Replace and go on

`indexing.forward_replace`

## Problem

A repair loop looks for the first defect in a text, replaces it, and starts again from the
beginning. Each round reads the part that is already repaired once more and copies the whole text.
If a replacement contains what is searched for, the loop never ends.

## When to use it

- A function finds the next defect: a quote that is not escaped, a line that is too long, a
  forbidden character in a certain context.
- A text can have many defects.
- The input is not under your control, so the loop must end whatever comes.

If a regular expression finds the defect, use `re.sub`: it works in the same way.

## Approach

Text in front of the last replacement needs no second look. Go on behind it, collect the pieces, and
join them once at the end. Every step moves forward in a text of fixed length, so the number of
steps is limited.

## Baseline implementation

[baseline.py](baseline.py) starts over after every repair. It gives up after a maximum number of
repairs; without that, a rule that finds its own output would hang.

## Optimized implementation

[optimized.py](optimized.py) calls `find(text, position)` with the original text and a position that
only grows:

1. The text between two repairs and the replacement are added to a list.
2. The next search starts at the end of the replaced part. After an insertion, which replaces
   nothing, it starts one character further.
3. The pieces are joined once.

A repair that lies before the position or outside the text is an error, not an endless loop.

## Usage

```python
from velopt.indexing import Repair, replace_forward


def next_tab(text, position):
    at = text.find("\t", position)
    return Repair(at, at + 1, "    ") if at >= 0 else None


assert replace_forward("a\tb\tc", next_tab) == ("a    b    c", 2)
```

## Benchmark

```bash
velopt bench indexing.forward_replace --quick
```

Unescaped quotes in a text get a backslash. Text and number of repairs must be equal.

## Time complexity

For n characters and r repairs: O(n), if `find` reads forward from its position. Starting over is
O(r × n).

## Space complexity

O(n) for the pieces and the result.

## Trade-offs

- **It is the same as starting over only if repairs do not influence each other**: no replacement
  creates a new defect, in itself or together with its neighbours, or removes a later one. This is
  the normal case for escaping and for replacing characters.
- Where a chain of repairs is wanted, the results differ: with the rule "two blanks become one",
  four blanks end as one when starting over, and as two when going forward. Let `find` take the
  whole run of blanks as one defect; then both agree again.
- With one or two repairs in a short text, any way is good enough.

## Limitations

- `find` sees the original text. It must not expect earlier repairs in it.
- After an insertion the next character is not searched. If a place needs an insertion and a
  replacement, return them as one repair.
- `ValueError` is raised for a repair before the position or outside the text. An exception from
  `find` is passed on, and no text is returned.
- There is no state; threads may call it.

## Tests

`tests/indexing/forward_replace` compares with starting over for rules with independent repairs on
random texts, shows where the two differ, and checks that faulty rules end.
