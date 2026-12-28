# Guard for regular expressions

`reliability.regex_guard`

## Problem

A pattern comes from a configuration file, a user or a model. With `(a+)+$` in it, a text of thirty
characters keeps `re` busy for minutes, and each further character doubles the time. The search
cannot be interrupted, and it holds the interpreter lock, so that the whole process stands still.

## When to use it

- Patterns are not written and reviewed by the people who run the program.
- You review patterns, and want the obvious traps to be found by a test.

## Approach

`re` tries all ways in which a pattern can match a text. How fast their number grows is decided by
the pattern alone. Look at its parsed form, refuse what can grow without bound, and limit the length
of the input for the rest.

## Baseline implementation

[baseline.py](baseline.py) passes the pattern to `re.search`.

## Optimized implementation

[optimized.py](optimized.py) turns the parsed pattern into a graph: a node for each character
position, an edge to each position that may come next. Then it looks for:

| Shape | Example | Growth |
|---|---|---|
| two walks over the same text from a node back to it | `(a+)+`, `(a\|aa)+`, `(\w+\s?)*` | exponential |
| a repeat that can hand over to a later one at many places | `\d+\d+`, `.*,.*` | polynomial |
| many overlapping choices without a repeat | `a?a?a?a?…aaaa` | the product of all |
| something optional, repeated a number of times | `(a?){20}` | exponential |

`check_pattern` raises `UnsafePattern` with the reason. `compile_guarded` returns an object with
`search`, `match` and `fullmatch` that also refuses long input.

## Usage

```python
from velopt.reliability import UnsafePattern, compile_guarded

for pattern in (r"^order-(\d+)$", r"^(\d+)*$"):
    try:
        guarded = compile_guarded(pattern, max_input=1000)
    except UnsafePattern as error:
        print(pattern, "refused:", error)
    else:
        print(pattern, "found", guarded.search("order-17").group(1))
```

Run the example with `velopt demo reliability.regex_guard`.

## Benchmark

```bash
velopt bench reliability.regex_guard --quick
```

Five harmless patterns on ordinary text and three bad ones on hostile text, which none of them
matches. Both ways must give the same results; a refused pattern counts as no match. The larger data
sets have only a few more hostile characters.

## Time complexity

O(n³) for a pattern with n positions in the worst case, and far less for ordinary ones; the work is
cut off at a fixed number of steps. The baseline is O(2^length of the text) for a bad pattern.

## Space complexity

O(n²) for the graph.

## Trade-offs

- **It refuses harmless patterns too.** `(.*)=(.*)` is refused because both parts match a text of
  equals signs. Say what you mean, `([^=]*)=(.*)`, and it passes and is faster as well.
- The check costs more than compiling the pattern. Do it once, when the configuration is loaded.
- An engine without backtracking, such as RE2, solves the problem for every pattern. If you can add
  that dependency, do.

## Limitations

- Refused in general: back references, conditional groups, `re.LOCALE` with overlapping repeats,
  patterns above 1000 characters or 500 positions, and everything the parser of this Python version
  names in a way that is not known here.
- Atomic groups and possessive repeats are judged like ordinary ones, although they backtrack less.
- An accepted pattern is not always fast: `search` begins again at each position, so its time can
  grow with the square of the length. That is what `max_input` is for.
- It reads the parser of `re`, which is not a public module. If a Python version removes or changes
  it, every pattern is refused, with that reason.
- `re.error` for an invalid pattern, `InputTooLong` for long input. Pure functions; thread-safe.

## Tests

`tests/reliability/regex_guard` holds lists of known bad and known good patterns, and compares the
verdict for many random patterns with a small backtracking matcher that counts its steps. It covers
flags, case folding, bytes, look-arounds, the limits, and a missing parser.
