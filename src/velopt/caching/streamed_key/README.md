# Key of a large request without a copy

`caching.streamed_key`

## Problem

To look up a large request in a cache, code often copies it deeply, removes the fields that do not
matter, dumps the rest as JSON and hashes the text. The request then exists three times, and
copying and dumping can take longer than the lookup saves. There is a second problem: when
somebody adds a field, nobody decides whether it belongs into the key.

## When to use it

- Requests are large: long texts, histories, attachments.
- Some fields matter for the answer and others do not, such as an id or a time.
- A wrong hit is worse than a miss.

## Approach

Name the fields that matter. Walk through them once and feed each value to the hash as it is
found, with its type and length in front. Refuse a request that has a field nobody has decided
about.

## Baseline implementation

[baseline.py](baseline.py): `copy.deepcopy`, remove the ignored fields,
`json.dumps(sort_keys=True)`, SHA-256.

## Optimized implementation

[optimized.py](optimized.py):

1. Checks that every field of the request is declared as relevant or ignored. Otherwise it raises
   `UnknownField` (`strict=False` turns this off).
2. Feeds the relevant fields to SHA-256 in sorted order. Names of mappings are sorted at each
   level, so the order in a dictionary does not matter.
3. Writes type and length before each value: `1`, `"1"` and `True` give different keys, and
   neighbouring texts cannot run into each other.
4. Collects short pieces up to a fixed size before it encodes and hashes them, and cuts long texts
   into slices of that size. No second copy of an attachment is made. Bytes are hashed in place.

## Usage

```python
from velopt.caching import digest_fields

request = {
    "model": "large",
    "messages": [{"role": "user", "content": "hello"}],
    "request_id": "7f3a",
}
key = digest_fields(request, relevant=("model", "messages"), ignored=("request_id",), version="2")
same = digest_fields(
    {**request, "request_id": "9c1d"}, ("messages", "model"), ignored=("request_id",), version="2"
)
assert key == same
```

## Benchmark

```bash
velopt bench caching.streamed_key --quick
```

Both variants make keys for requests of which some are equal in all fields that matter. The keys
themselves differ, so what is compared is which requests share one. Look at time and at the Python
peak.

## Time complexity

O(size of the relevant fields), plus sorting the names. The baseline has the same order but walks
through the request three times: copy, dump, hash.

## Space complexity

O(depth of nesting) and one slice of text. The baseline holds a copy of the request's structure
and two copies of its content as JSON, one as text and one as bytes.

## Trade-offs

- **The gain comes from long texts.** Each value costs a few Python steps. For a request made of a
  very large number of tiny values the walk is not faster than the dump, which runs in C.
- For small requests either way takes no time worth measuring; use this one for the check of
  unknown fields.
- `strict` means that a new field stops requests until somebody declares it. In a service you may
  prefer to catch `UnknownField`, skip the cache and log it.

## Limitations

- Two requests that mean the same but are written differently, `1` and `1.0` for example, get
  different keys. That costs a miss, never a wrong hit.
- Names of fields must be text. Values of other types (dates, objects) raise `TypeError`; convert
  them first.
- The request must not be changed by another thread while its key is made.
- A structure that contains itself ends in a `RecursionError`.
- The tenant and the permissions belong into the key as well; see
  [scoped_keys](../scoped_keys/README.md).
- The function is pure, thread-safe, and does not block on anything.

## Tests

`tests/caching/streamed_key` checks that changing any relevant value changes the key and changing
an ignored one does not, on random nested requests; that nothing is copied; long and unusual
texts; unknown fields; and refused types.
