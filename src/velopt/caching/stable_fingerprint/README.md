# A fingerprint that survives new options

`caching.stable_fingerprint`

## Problem

Stored results carry a digest of the settings that shaped them. A release adds one option. Every
digest changes, so every stored result looks outdated, although none would come out differently.

## When to use it

- Results are expensive and are kept across releases of the program that makes them.
- The program keeps gaining options, and a new one usually starts as "as before".
- You can say for each new option which value reproduces the old behaviour.

## Approach

Split the settings into three kinds. The original ones are always part of the digest. A later
addition enters only when its value differs from the reference value it was introduced with.
Options that cannot affect the output are declared so and never enter. Anything else is an error.

The reference is frozen beside the code. It is not the current default: when a default changes
later, the value now differs from the reference, so old results are rightly stale.

## Baseline implementation

[baseline.py](baseline.py) digests all settings as JSON with sorted keys.

## Optimized implementation

[optimized.py](optimized.py):

- `canonical(value)` writes a value in one way only. Kinds are tagged, so `1`, `1.0`, `True` and
  `"1"` differ; keys and set members are sorted; NaN is refused.
- `Fingerprint(original, later, irrelevant)` digests names and values. Two settings give the same
  input only if they agree in every setting that counts. Unknown and missing settings are errors.
- `check_declaration(...)` is for a test in your project. It compares the declared names with the
  options the program really has, and pins the digest of the original set.

## Usage

```python
from velopt.caching import Fingerprint

fingerprint = Fingerprint(
    original=["width", "language"],
    later={"sharpen": False},  # False is what happened before the option existed
    irrelevant=["workers"],
)
old = fingerprint.original_digest({"width": 800, "language": "en"})
now = {"width": 800, "language": "en", "sharpen": False, "workers": 8}
print(fingerprint.of(now) == old)  # True
print(fingerprint.of({**now, "sharpen": True}) == old)  # False
```

In a test of your project:

```python
from velopt.caching import Fingerprint, check_declaration

fingerprint = Fingerprint(original=["width"], later={"sharpen": False})
check_declaration(
    fingerprint,
    program_options=["width", "sharpen"],  # read these from the program
    original_values={"width": 800},
    pinned_digest=fingerprint.original_digest({"width": 800}),  # write the text here instead
)
```

## Benchmark

```bash
velopt bench caching.stable_fingerprint --quick
```

A store is asked for every document after each of seven releases. The outputs of both variants must
be equal, so a wrongly reused result would stop the run. Compare the computed counts. In
`new-options-used` every new option is turned on as soon as it appears; then each release
recomputes, and only the release that adds an irrelevant option is saved.

## Time complexity

O(size of the settings) for one digest, plus sorting of keys. It does not depend on the results.

## Space complexity

O(size of the settings).

## Trade-offs

- It saves recomputation only for options that stay at their reference. If users set new options,
  or an option is introduced with a default that differs from the reference, results are recomputed
  and nothing is gained.
- Someone has to choose each reference correctly. A wrong one keeps outdated results in use, which
  is worse than computing too much. If in doubt, make the new option part of a new version number.
- A declaration is one more thing to keep. The test helper keeps the names honest.

## Limitations

- It knows about settings, not about code. If a release changes what the code does with the same
  settings, put a version of the code among the original settings (`caching.content_store` shows
  how to name results after code and settings).
- Never edit a reference, and never move a name between the kinds. The pin does not see an edited
  reference.
- An option that is removed again: if it is original, keep passing its old fixed value. If it is
  later, remove it only when the program behaves like its reference.
- Lists and tuples count as the same. `0.0` and `-0.0` differ. Enum members and other subclasses
  are refused; pass their plain values.
- The first switch from a digest of everything changes every digest once. To keep old entries,
  read them through (`caching.old_layout_read_through`).
- It does not say which results to drop after a change of data or rules
  (`caching.selective_invalidation`).

## Tests

`tests/caching/stable_fingerprint` checks the encoding (order, kinds, nesting, `None`, NaN,
surrogates), compares the digest inputs of many random settings, covers every error and the test
helper, and replays the releases of the benchmark.
