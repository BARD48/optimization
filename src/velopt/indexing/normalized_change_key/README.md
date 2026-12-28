# Change key over normalised content

`indexing.normalized_change_key`

## Problem

A source gives different bytes on every fetch: a time stamp, a session token, attributes in
another order. A digest of the bytes calls it changed each time, and it is parsed, embedded and
indexed again for nothing.

## When to use it

- Items are fetched repeatedly from a source that adds noise, and processing is costly.
- You can write down what counts as content.

`indexing.skip_unchanged` compares the bytes and keeps the whole manifest; `io.conditional_fetch`
asks the server. Use this when the bytes really differ; it can provide the key for either.

## Approach

Equal raw digest: done. Otherwise extract and normalise the content and compare its digest. The
version of the extractor and the metadata that matters are part of the key. An extractor that
fails means changed.

## Baseline implementation

[baseline.py](baseline.py), `raw_changed`.

## Optimized implementation

[optimized.py](optimized.py), `ChangeKey.check` returns the verdict, the reason and the key to
store once the item has been processed.

## Usage

```python
from velopt.indexing import ChangeKey

keys = ChangeKey(lambda raw: b" ".join(raw.split()), version="whitespace-1")
stored = keys.check(b"a  b", metadata={"title": "t"}).key
print(keys.check(b"a b", stored, metadata={"title": "t"}).why)
print(keys.check(b"a b", stored, metadata={"title": "other"}).why)
```

Run the example with `velopt demo indexing.normalized_change_key`.

## Benchmark

```bash
velopt bench indexing.normalized_change_key --quick
```

Pages are processed, fetched again with other noise, and about one in ten amended. Both variants
must end with the same index. Look at `reprocessed`.

## Time complexity

O(bytes) for equal content; otherwise the extraction on top.

## Space complexity

A few dozen bytes per item.

## Trade-offs

- If the bytes are stable, it only adds a second digest.
- If extraction costs nearly as much as processing, little is saved.

## Limitations

- A change is noticed exactly as far as the extractor shows it. Dropping images, links or hidden
  fields means their changes are missed.
- Store the key only after processing succeeded, or a failed item will look done.
- `ValueError` for an empty version or metadata with NaN; `TypeError` for metadata that is not
  JSON. Thread-safe.

## Tests

`tests/indexing/normalized_change_key` covers noise, seeded real changes, metadata, the version,
a failing extractor and keys stored as JSON.
