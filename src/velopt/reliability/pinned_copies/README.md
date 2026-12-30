# Pinned copies of a rule

`reliability.pinned_copies`

## Problem

A fast path repeats a rule that is defined elsewhere: which files are allowed, what counts as
deleted, who may see what. On the day it is written, a test shows that both give the same answers.
A year later somebody changes the rule and does not know about the copy. The test still passes,
because its examples do not touch what was changed.

## When to use it

- One rule has several definitions, often in different languages, and there is a good reason not to
  have only one.
- A difference between them is worse than a test that fails now and then for a review.

## Approach

Give every definition a fingerprint and keep the fingerprints next to the code. When any of them
changes, a test fails, names all places, and stays red until somebody has compared them and says so.

## Baseline implementation

[baseline.py](baseline.py) compares the rule and its copy on a few examples.

## Optimized implementation

[optimized.py](optimized.py):

1. A `Definition` points to a name in a Python file, to a passage between two texts in any other
   file, or to a whole file.
2. Python code is read as a syntax tree. Layout, comments and docstrings leave no trace in the
   fingerprint, everything else does. If a name is defined several times, for example in two branches
   of an `if`, all of them count.
3. In other files, blank lines and the amount of white space do not count.
4. `check()` fails if a definition changed, is missing, or was never reviewed. A definition that is
   gone is a failure, not a success with one thing less to compare.
5. `review("why they agree")` stores the present fingerprints with the note. It is an edit of a file
   under version control, so it shows up in the next code review.

## Usage

```python
from pathlib import Path

from velopt.reliability import Definition, RuleChanged, RulePin

Path("rules.py").write_text("LARGEST = 100\n")
Path("views.sql").write_text("CREATE VIEW small AS\nSELECT * FROM files WHERE size <= 100;\n")

pin = RulePin(
    "largest file",
    [
        Definition("rules.py", "LARGEST"),
        Definition("views.sql", between=("CREATE VIEW small", ";")),
    ],
    store="pins.json",
)
pin.review("100 in both places")  # once, by hand
pin.check()  # in a test

Path("rules.py").write_text("LARGEST = 200\n")
try:
    pin.check()
except RuleChanged as error:
    print(error)
```

## Benchmark

```bash
velopt bench reliability.pinned_copies --quick
```

Edits to a rule with a copy: harmless ones, gross ones, and some that the examples do not show.
Both checks have to agree on the first two kinds. Compare how many hidden changes are noticed.

## Time complexity

O(size of the files that hold the definitions).

## Space complexity

O(largest file) while checking, and a short text for each definition in the store.

## Trade-offs

- Every change of the rule asks for a review, also one that leaves its meaning alone. That is the
  purpose, and it is a nuisance for a rule that changes every week.
- The fingerprint does not know whether the definitions agree. Somebody has to look. Keep the test
  with examples as well: it helps to do that.
- The best copy is none. If the fast path can call the rule or be generated from it, do that.

## Limitations

- Only the text of the definitions is pinned, not what they call or import. Give the helpers and
  constants of the rule as definitions of their own.
- A name that is only imported or assigned inside of a function is not found.
- Whitespace inside quotes in other files than Python does not count either, and comments there do.
- `RuleChanged` is an `AssertionError`, so tests show it as a failure. It holds the labels in
  `changed`, `missing` and `unreviewed`.
- `ValueError` for less than two definitions, for the same one twice and for an empty note. A
  damaged store raises the error of the JSON reader.
- Checks may run at the same time; reviews must not.
- A definition may live only in a running database, such as a row policy or a function. Export it
  from the server's catalog into a file and pin that file, with the export as part of the test. Show
  once, with a deliberate change on the server, that the check can fail.

## Tests

`tests/reliability/pinned_copies` covers edits that must not and edits that must fail the check,
branches, missing and unreadable definitions, several rules in one store, and fingerprints that
have to be the same in every version of Python.
