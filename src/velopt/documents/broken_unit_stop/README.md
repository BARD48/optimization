# Stop at the first broken unit

`documents.broken_unit_stop`

## Problem

A generator that writes structured text, such as a recognition or language model or an exporter, can
lose its way long before it repeats itself exactly. It then writes until its length limit, and all
of that is paid for and thrown away, often together with the good beginning.

## When to use it

- The output consists of units with opening and closing markers, and arrives in pieces.
- The generator can be stopped, and the rest can be asked for separately.
- For loops of exact copies in plain text, `documents.repetition_stop` needs no markup at all.

## Approach

Judge the text while it streams, by rules that sound output of the format always obeys:

- every unit opens and closes with proper markers, and nesting stays legal;
- no unit covers ground that an earlier sibling already covered (you say where a unit lies);
- no unit is far longer than all earlier ones of its name;
- running text does not show the same line many times in a row (digits ignored), and no window of
  it compresses far better than ordinary text.

At the first violation, stop, and keep what came before the offending unit. Judge once more at the
end, because a normal ending can be broken too.

## Baseline implementation

[baseline.py](baseline.py) reads until the generator ends.

## Optimized implementation

[optimized.py](optimized.py): `BrokenUnitGuard` reads markers and bodies as they come. A marker
that is cut by the border of a chunk is held until the rest arrives. It keeps a stack of the open
units, for each running unit the current line and a window of characters, and the places of the
units seen, sorted by where they begin. The text before is not read again.

`read_until_broken` feeds the guard, closes the generator at a violation and returns the sound
prefix. `limits_from` derives the thresholds from outputs that you know to be sound.

## Usage

```python
from velopt.documents import BrokenUnitGuard, Markers, limits_from, read_until_broken


def place(name, attributes):
    if not attributes:
        return None
    first, last = attributes.split("-")
    return int(first), int(last)


markers = Markers(children={"": ["text", "table"], "table": ["row"]})
sound = ["[[text 0-2]]Two lines\nof text.[[/text]]\n[[table 2-3]][[row]]a | 1[[/row]][[/table]]"]
limits = limits_from(sound, markers, place=place)

stream = ["[[text 0-2]]Fine.[[/te", "xt]]\n[[text 1-2]]Again the same lines.", "[[/text]]"]
result = read_until_broken(stream, BrokenUnitGuard(markers, limits, place))
print(result.broken.reason, repr(result.text))
```

| Result | Meaning |
|---|---|
| `text` | the sound prefix, or everything |
| `broken` | `None`, or the reason, where the offending unit begins and where it was noticed |
| `characters_read` | how much was taken from the generator |

A place is all beginnings and then all ends: `(first, last)` or `(left, top, right, bottom)`. The
place function returns `None` for a unit without a place and raises `ValueError` for attributes that
cannot be read, which counts as a violation.

## Benchmark

```bash
velopt bench documents.broken_unit_stop --quick
```

Three pages arrive a few characters at a time; one goes wrong half way, with a counter in its loop.
Sound pages must be whole, and of the other everything before the offending unit. The figure to read
is the number of characters read. The generator costs nothing here, so the time shows only what the
guard itself costs.

## Time complexity

For each chunk, linear in the chunk, plus one compression of `window` characters for every quarter
window of running text. A new place is compared with the siblings that can reach it on the last
axis: few for lines and for boxes in reading order, but all of them if most units lie side by side
at the same height.

## Space complexity

The open units with their windows, and one place for every unit that has one.
`read_until_broken` also keeps the text, as the baseline does.

## Trade-offs

- The guard is pure cost for sound output. It pays only if generation is expensive and runs do go
  wrong.
- Tight limits stop earlier and cut sound text more often. Derive them from real, sound outputs,
  including the longest tables and lists you expect.
- The cut is made before the offending top-level unit. Sound rows of a long table that goes wrong
  near its end are given up with it.

## Limitations

- **The rules see form, not content.** Well-formed nonsense passes.
- Endlessly many small sound units without a place (the same empty row again and again) pass. Join
  this with a length limit, or with `documents.repetition_stop`.
- One unit around the whole document turns "the sound prefix" into nothing. Leave such a wrapper
  out of the format.
- A body must not contain the start of a marker.
- The first unit of a name has no size limit, and the line and compression rules look only at
  running text directly inside the units named for it.
- Lines longer than 1000 characters are not compared with each other.
- Ignoring digits, a column of equal words with different numbers is "the same line". Keep tables in
  units that are not running text, or raise `max_same_lines`.
- `ValueError` for limits out of range, for a guard that is used again, and from `limits_from` for
  unsound samples. An error of the generator or of the place function is raised.

## Tests

`tests/documents/broken_unit_stop` feeds sound and broken documents in one piece, character by
character and in random chunks and requires the same answer; breaks each rule on purpose; cuts a
document at every position; checks that long tables and uniform lists pass, that derived limits
accept their samples, that the generator is closed, and that no more than a chunk and a marker is
held back.
