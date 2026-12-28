# Passing stored vector text through

`vectors.pass_stored_text`

## Problem

A job copies rows with a vector column to another table or index. The driver delivers the vector as text, the
program parses it into a list of floats, and writes the list as text for the insert. Nothing has changed, but
every component was converted twice.

## When to use it

- Vectors are copied, moved or exported without being computed with.
- Source and target use the same text form.
- The text still has to be checked, because it goes into a statement or a file.

## Approach

A regular expression says whether the text is a vector. If it is, the text itself is passed on.

## Baseline implementation

[baseline.py](baseline.py) reads the vector with `json.loads`, checks it, and writes it with `repr` and `join`.

## Optimized implementation

[optimized.py](optimized.py) matches the whole text against one pattern: a bracket, JSON numbers separated by
commas, a bracket. All repeats in it are possessive (Python 3.11): what they took, they never give back. So a
text that is wrong at its end fails in one pass, and no input can make the match slow. The number of
components is the number of commas plus one.

## Usage

```python
from velopt.vectors import copy_vector_text

stored = "[0.1,-2.0,1e-07]"
assert copy_vector_text(stored, dims=3) is stored

for wrong in ("[0.1,-2.0", "[0.1, 2.0]", "[NaN]", "[1.0]; DROP TABLE x"):
    try:
        copy_vector_text(wrong)
    except ValueError as error:
        print(error)
```

Run the example with `velopt demo vectors.pass_stored_text`.

## Benchmark

```bash
velopt bench vectors.pass_stored_text --quick
```

The rows are in the form that `repr` gives, so both ways must return the same text.

## Time complexity

O(n) in the length of the text for both. The check reads each character once.

## Space complexity

Nothing is copied: the same string is returned. The baseline builds a list of floats and a second text.

## Trade-offs

- If the database can copy the rows by itself (`INSERT ... SELECT`), no vector has to travel at all.
- The digits are passed on as they are. If the target must have one canonical form, for a hash or a
  comparison, write the vector anew.
- A trusted source and a parameterised statement may not need the check. Then pass the text on without it.

## Limitations

- Only the form `[v,v,...]` without spaces. An empty vector is refused.
- **Values are not checked**, only their spelling: `1e999` passes, and the target has to refuse it.
- A `str` is expected; decode bytes first. Everything else raises `TypeError`.
- `ValueError` for any other text, without its content in the message.
- Safe in threads. It does not wait.

## Tests

`tests/vectors/pass_stored_text` compares the verdicts with a JSON parser for random and damaged texts, checks
that the same object comes back, and runs long texts that fail at their last character.
