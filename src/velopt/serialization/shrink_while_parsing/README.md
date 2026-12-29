# Shrink records while they are parsed

`serialization.shrink_while_parsing`

## Problem

A large JSON answer holds many thousand records. Each is decoded into a dictionary with all its
members, although the program needs one or two of them, and some members of the answer only repeat
what others say. For a moment the memory holds many times the size of the text.

## When to use it

- The answer is many small records of known shapes, and little of each is kept.
- Memory is what hurts: large answers, or many at the same time.
- A sender cannot be asked for fewer members.

## Approach

Give the decoder a function for objects. It is called as soon as an object is complete, and what it
returns takes the object's place. Recognise each kind of record and return only what is needed.

## Baseline implementation

[baseline.py](baseline.py) decodes the whole document and replaces the records afterwards.

## Optimized implementation

[optimized.py](optimized.py):

1. A `Kind` is recognised by the exact set of its member names (some may be optional), or by a
   marker member with a declared word.
2. Kinds that could both fit one object are refused when the call starts, so recognition does not
   depend on their order.
3. An object of no kind is kept as it is, or refused with `UnknownShape`.
4. `json.loads` calls the function through `object_hook`, after the last value of a repeated name
   has won, as usual.
5. Redundant members are left out by the kind of the object that holds them.
6. Bytes are decoded first and then released.

`serialization.extract_field` reads one top-level member, `serialization.skip_numbers` leaves
numbers unbuilt, and `memory.compact_records` keeps records small once they exist.

## Usage

```python
from velopt.serialization import Kind, loads_shrunk

answer = '{"rows": [{"id": 1, "name": "a", "note": "long"}], "count": 1}'
kinds = [Kind(lambda row: (row["id"], row["name"]), keys={"id", "name"}, optional={"note"})]
assert loads_shrunk(answer, kinds) == {"rows": [(1, "a")], "count": 1}

kinds = [Kind(lambda event: event["text"], marker=("type", "word"))]
print(loads_shrunk('[{"type": "word", "text": "hi", "box": [1, 2]}]', kinds))
```

| Argument | Meaning |
|---|---|
| `data` | `str`, or bytes as `json.loads` takes them |
| `kinds` | `Kind(shrink, keys=..., optional=...)` or `Kind(shrink, marker=(name, word))` |
| `unknown` | `"keep"` (default) or `"refuse"` |

Run the example with `velopt demo serialization.shrink_while_parsing`.

## Benchmark

```bash
velopt bench serialization.shrink_while_parsing --quick
```

Both variants must return the same values. Read the Python peak. The data set `kept_whole` keeps
every record: there the function is called for nothing.

## Time complexity

O(n). The parser stays the fast one in C, but it makes a Python call for every object. That is
slower than `json.loads` without a hook; it may be quicker than decoding and then walking
the whole tree, as the baseline does. Measure with your data.

## Space complexity

The text, the shrunk result, and the dictionaries of the objects that are still open. Each record
is built in full for a moment, because the function runs after its members.

## Trade-offs

- It saves memory, not parsing: every member is read and built before it is dropped.
- The text stays in memory while it is parsed, and often weighs more than the shrunk result. Do not
  keep the bytes too: write `loads_shrunk(read(), kinds)` rather than holding them in a variable.
- With small answers, or when most members are needed, decode as usual.

## Limitations

- A shape is only as unambiguous as your data. Two records with the same member names but another
  meaning look alike by keys; use a marker then.
- Recognition sees the values after the inner records were shrunk. A marker member whose value
  was an object that shrank to the marker's word counts as the marker.
- With `"keep"`, a record whose shape changed (a new member) stays a dictionary, and the program
  meets it where it expects the small value. Use `"refuse"` where that must not happen silently.
- A record inside a value that a repeated name overwrites is still shrunk or refused.
- Nothing is streamed: an error at the end of the document comes after the work on the start.
- No state between calls; safe in any thread. It does not wait.

## Tests

`tests/serialization/shrink_while_parsing` compares with decoding first on random documents,
including repeated names, and covers overlapping kinds, unknown shapes, errors, the release of the
bytes and the peak of memory.
