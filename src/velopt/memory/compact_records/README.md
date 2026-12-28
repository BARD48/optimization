# Compact records

`memory.compact_records`

## Problem

A record made of small dictionaries, lists and strings takes many times the memory of its data:
each object has a header, each dictionary spare room, each reference eight bytes. A process that
holds a large number of such records spends most of its memory on that.

## When to use it

- Many records are held for long, and only a few of them are read at a time.
- The records do not change after loading.

## Approach

Encode each record once, put the bytes behind each other in one buffer, and decode a record when
somebody reads it.

## Baseline implementation

[baseline.py](baseline.py) is a list of the record objects.

## Optimized implementation

[optimized.py](optimized.py), `CompactRecords`:

1. Encodes each record with `pickle`, which gives back every built-in type exactly: tuples stay
   tuples, integer keys stay integers, `None` stays `None`.
2. Appends the bytes to one buffer and the end position to an integer array.
3. Offers `len`, indexing with negative numbers and slices, iteration and `in`, like a list.

`pickle` is unsafe for bytes from others. Here one object makes the bytes, reads them and never
hands them out.

## Usage

```python
from velopt.memory import CompactRecords

rows = CompactRecords({"id": n, "tags": ["new"], "parent": None} for n in range(1000))
print(len(rows), rows[-1]["id"], rows.nbytes)
for row in rows[:2]:
    print(row)
```

Pass a generator, not a list: then the full objects never exist at the same time.

Run the example with `velopt demo memory.compact_records`.

## Benchmark

```bash
velopt bench memory.compact_records --quick
```

Nested records are loaded from JSON lines, held, and one in ten is read back. `held_bytes` is the
memory that stays; it is the point of the comparison, not the time.

## Time complexity

Building is O(total size). Reading one record is O(its size), where a list answers in O(1).

## Space complexity

The encoded bytes, eight more for each record, and the spare room of a growing buffer. A record
that is read exists as objects only while the caller holds it.

## Trade-offs

- **Every read costs a decode.** If most records are read again and again, keep them as objects, or
  put a small cache in front.
- Reading one field decodes the whole record. For flat records of equal shape, one array for each
  field is smaller and quicker.
- Many equal strings can also be shared (`memory.shared_strings`) while the records stay objects.

## Limitations

- Read-only. To change a record, build a new container.
- A read returns a fresh object, so `rows[0] is rows[0]` is false and changes to it are not kept.
- `RecordError` (a `ValueError`) names the position of a record that cannot be encoded, for example
  one that holds a lambda, a lock or an open file. No container is made then.
- Objects of your own classes are stored by reference to their class, as `pickle` always does.
- Reading from several threads is safe.

## Tests

`tests/memory/compact_records` compares nested, empty, unicode and unusual values after the round
trip, with their types, and covers indexing, slices, independence of copies and refused values.
