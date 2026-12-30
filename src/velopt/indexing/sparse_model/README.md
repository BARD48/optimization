# Sparse linear model in typed arrays

`indexing.sparse_model`

## Problem

A small text classifier is a table of words and weights. To use it, a program loads an array library
that is many times larger than the model, or reads a JSON file into a dictionary, which takes time
at every start and an object for each word and each number.

## When to use it

- A linear model (logistic regression, linear SVM, a naive Bayes score) was trained elsewhere and is
  only applied here.
- An input has few features: the words of a message, the fields of a record.
- The program starts often, or many processes load the model: command lines, serverless functions,
  small workers.

## Approach

To score an input, only the weights of its own features are needed. Keep the hashes of the feature
names and the weights in two typed arrays, sorted by hash. A binary search finds a weight, and
loading is copying two blocks of memory.

## Baseline implementation

[baseline.py](baseline.py) is a dictionary of floats stored as JSON.

## Optimized implementation

[optimized.py](optimized.py):

1. Hashes a feature name to 8 bytes with BLAKE2. Python's own `hash()` differs from process to
   process and cannot be stored.
2. Sorts by hash and keeps `array("Q")` and `array("d")`. The weights are the same 64 bit numbers as
   before, so the scores are the same, not nearly the same.
3. `to_bytes` writes a header with a format version, the arrays in little-endian order and a
   checksum. `from_bytes` checks all of it before it builds a model.

## Usage

```python
from velopt.indexing import SparseLinear

model = SparseLinear.from_weights({"free": 1.2, "prize": 2.0, "meeting": -1.5}, bias=-1.0)
assert model.decide(["free", "prize", "today"])
assert model.score({"meeting": 2.0}) == -4.0

copy = SparseLinear.from_bytes(model.to_bytes())
assert copy.score(["free"]) == model.score(["free"])
```

For several classes, keep one model per class and take the highest score.

## Benchmark

```bash
velopt bench indexing.sparse_model --quick
```

Two pairs to compare: loading a stored model and classifying ten texts, and classifying with a model
that is already loaded. The scores must be equal; the size of the stored model is shown.

## Time complexity

Loading: O(n) as a memory copy, against parsing n names and numbers. Scoring: O(f log n) for f
features, against O(f) with a dictionary.

## Space complexity

16 bytes per weight, in memory and in the file. A dictionary needs an entry, a string and a float
object for each.

## Trade-offs

- **Scoring is slower than with a dictionary**, because every feature is hashed in Python code and
  searched. A process that loads once and classifies for hours is better off with the dictionary if
  it has the memory.
- For dense inputs or large batches, use an array library; that is what it is made for.
- The names are gone: you cannot list the most important features of a stored model. Keep the
  training output.

## Limitations

- Two names with the same 8 byte hash are refused when the model is built (`ValueError`). A name
  that is not in the model could share a hash with one that is; the chance is about n / 2^64.
- `ValueError` is also raised for a bias or weight that is not finite.
- `from_bytes` raises `SparseModelError` (a `ValueError`) for foreign, damaged or cut-off data and
  for another format version. The checksum does not protect against deliberate changes.
- Zero weights are dropped. Feature names are compared exactly: fold case as in training.
- Immutable after construction; threads may share a model.

## Tests

`tests/indexing/sparse_model` compares scores and decisions with the dictionary on random models,
before and after storing, changes and cuts every byte of a stored model, and pins the hash and the
layout, so that stored models stay readable.
