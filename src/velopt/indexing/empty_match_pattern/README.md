# Patterns that match nothing

`indexing.empty_match_pattern`

## Problem

To remove "a title, a degree, both, or neither", people write `(?:Prof\. )?(?:Dr\. )?`. "Neither" is
an empty match, and it is found between any two characters of the text. The substitution is made
once per character, replaces nothing by nothing, and gives the right text at a high price. With a
replacement that is not empty, the text is even wrong.

## When to use it

- A pattern is made of optional parts only and is used with `sub`, `split` or `finditer`.
- Patterns come from a configuration or are put together by code, and should be checked.

## Approach

At least one part must really be there. "a, b or both" is the same as "a, then perhaps b; or b".
Written like this, the pattern has no way to match nothing, and the engine passes over places where
no part begins.

## Baseline implementation

[baseline.py](baseline.py) puts a question mark behind each part.

## Optimized implementation

[optimized.py](optimized.py) has two functions:

- `safe_remove_pattern(parts)` builds one alternative for each part: this part, then all later ones,
  each optional. The order of the alternatives makes it find the same pieces as the baseline. Parts
  that can match nothing themselves are refused, because they would bring the problem back.
- `find_empty_matches(patterns)` tries patterns on an empty text and next to every ASCII character,
  and returns those that match an empty piece. Use it in a test over your own patterns.

## Usage

```python
from velopt.indexing import find_empty_matches, safe_remove_pattern

titles = safe_remove_pattern([r"\bProf\. ", r"\bDr\. "])
assert titles.subn("", "Prof. Dr. North and Dr. East") == ("North and East", 2)

assert find_empty_matches([r"\d+", r"\d*", r"(?:a)?(?:b)?"]) == [r"\d*", r"(?:a)?(?:b)?"]
```

## Benchmark

```bash
velopt bench indexing.empty_match_pattern --quick
```

Four kinds of remarks are removed from a text by both patterns. The texts must be equal; the number
of substitutions is shown.

## Time complexity

O(n) places are tried in both cases. The baseline also makes O(n) matches and pieces; here there is
one for each place where something is removed.

## Space complexity

The baseline collects a piece per character before it joins them. Here there is one per removal. The
pattern itself has O(p²) parts for p parts.

## Trade-offs

- If each part is removed wherever it stands, and the order does not matter, a plain `a|b|c` is
  simpler and does the same for removals.
- With dozens of parts the pattern becomes large. Put a check in front instead:
  `(?=a|b|c)(?:a)?(?:b)?(?:c)?`.

## Limitations

- `find_empty_matches` never accuses a pattern wrongly, but it can miss one that matches nothing
  only in a special context, such as `(?=two words)`. Give samples that contain the context.
- `ValueError` is raised for no parts, a part with a capturing group and a part that can match
  nothing. An invalid pattern raises `re.error`.
- Flags such as `(?i)` inside a part are not possible; use `flags`.
- With a replacement that is not empty, the result differs from the baseline's, which inserts the
  replacement everywhere.
- Patterns do not change; threads may share them.

## Tests

`tests/indexing/empty_match_pattern` compares the cleaned text and all non-empty matches with the
optional form on random texts and overlapping parts, counts the substitutions, and checks the helper
on patterns of both kinds.
