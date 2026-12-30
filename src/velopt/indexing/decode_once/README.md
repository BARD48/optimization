# Decode once, ask all terms

`indexing.decode_once`

## Problem

A record holds hundreds of values in one compressed field. A handy helper returns one value of it,
and a query with eight terms calls the helper eight times. Each call unpacks the whole record.

## When to use it

- Several values are read from the same packed field: compressed JSON, a sparse vector, a blob.
- Unpacking costs far more than looking a value up.
- The per-value access is hidden, in a helper, a property or an operator of a database.

## Approach

Turn the loops around. The outer loop goes over the records, and each is unpacked once. The inner
loop asks the unpacked record for all terms.

## Baseline implementation

[baseline.py](baseline.py) has a helper `weight_of(packed, term)` and calls it for each term.

## Optimized implementation

[optimized.py](optimized.py) decodes a candidate, sums up all query terms from it, and lets it go
before the next one. The terms are added in the same order as before, so the scores are equal to the
last digit. An empty query decodes nothing.

## Usage

```python
import json
import zlib

from velopt.indexing import score_decoded

records = [(1, zlib.compress(b'{"red": 0.5, "blue": 2.0}')), (2, zlib.compress(b"{}"))]
scores = score_decoded(
    {"red": 1.0, "blue": 0.25}, records, decode=lambda data: json.loads(zlib.decompress(data))
)
assert scores == [(1, 1.0), (2, 0.0)]
```

## Benchmark

```bash
velopt bench indexing.decode_once --quick
```

Records of 150 weights as compressed JSON and a query of eight terms. The scores must be equal; the
number of decoded records is shown.

## Time complexity

For n records of width w and t terms: O(n × (w + t)) instead of O(n × w × t).

## Space complexity

One decoded record at a time, as before.

## Trade-offs

- With a single term there is no difference.
- The same mistake occurs in databases: an expression such as `field -> 'a'`, written eight times,
  may unpack a large field eight times. Expand the field once, for example with a lateral join.
- If the same records are asked again and again, keep them decoded or build an index instead.
- A format that can read one value without unpacking the rest removes the problem.

## Limitations

- `decode` must return a mapping with `get`. A weight of `None` counts as missing.
- Exceptions from `decode`, for a damaged record for example, are passed on; no scores are returned
  then.
- Every candidate gets a score, 0.0 if it has none of the terms.
- There is no state; threads may call it.

## Tests

`tests/indexing/decode_once` compares the scores with the plain way on random records, and counts
the calls of `decode` and the decoded records that are alive.
