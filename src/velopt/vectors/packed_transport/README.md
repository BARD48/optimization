# Packed transport of vectors

`vectors.packed_transport`

## Problem

Two programs exchange vectors as JSON. Each component takes about twenty characters, and both sides spend most
of their time on turning floats into digits and digits into floats.

## When to use it

- You control both ends: a service and its workers, a cache, a file format of your own.
- Many vectors are moved, and single precision is enough, as it is for most similarity searches.
- JSON around it is required: the packed form then travels as Base64 in one string.

## Approach

Send the components as binary numbers, as they are in memory. A short header says how many vectors there are, how
long they are, and of what type. The reader checks it against the length of the payload.

## Baseline implementation

[baseline.py](baseline.py) uses `json.dumps` and `json.loads` and checks the shape.

## Optimized implementation

[optimized.py](optimized.py):

1. Writes a header of 16 bytes: a mark, the version, the type, the number of vectors and of components.
2. Packs each vector with one `struct` call, always little-endian, so that the bytes do not depend on the
   machine.
3. When reading, compares the exact length with the header before anything is built, then unpacks one vector
   for each step.
4. Refuses NaN, infinities and values too large for the type on both sides.

| `kind` | bytes | significant digits | largest value |
|---|---|---|---|
| `"f8"` | 8 | all of a Python float | about 1.8e308 |
| `"f4"` | 4 | about 7 | about 3.4e38 |
| `"f2"` | 2 | about 3 | 65504 |

## Usage

```python
from velopt.vectors import pack_vectors, unpack_vectors

payload = pack_vectors([[0.5, -1.25], [3.0, 0.1]], kind="f4")
assert len(payload) == 16 + 2 * 2 * 4

first, second = unpack_vectors(payload, count=2, dims=2)
assert first == [0.5, -1.25]
assert second[0] == 3.0 and abs(second[1] - 0.1) < 1e-8  # rounded to single precision

text = pack_vectors([[0.5, -1.25]], as_text=True).decode()  # Base64, to go inside JSON
assert unpack_vectors(text.encode(), as_text=True) == [[0.5, -1.25]]
```

Run the example with `velopt demo vectors.packed_transport`.

## Benchmark

```bash
velopt bench vectors.packed_transport --quick
```

Each variant packs and unpacks the same vectors. The result must equal the original after it was rounded once to
the stored type. The size of the payload is reported.

## Time complexity

O(n) for both. No component is converted to or from decimal digits.

## Space complexity

2, 4 or 8 bytes for each component, a third more in Base64, and once more while the parts are joined.

## Trade-offs

- Nobody can read the payload without a program. For debugging and for open interfaces, text is better.
- `"f4"` and `"f2"` are not exact. Round once, at the end: a vector that goes through `"f2"` twice stays the same,
  but one that goes through text with few decimals first can end up different.
- Base64 inside JSON gives back a part of the gain in size.
- If both ends use an array library, its own buffers can be sent without going through lists.

## Limitations

- All vectors have the same number of components, at least one. No names or numbers of items are stored.
- There is no checksum: the length is checked, but a changed bit in a component is not noticed.
- `ValueError` for everything that is wrong with the values or with the payload.
- An empty list of vectors is a valid payload of 16 bytes.
- Pure functions, safe in threads. They do not wait.

## Tests

`tests/vectors/packed_transport` checks the bytes against a layout written by hand, round trips for all types with
random bit patterns, exact rounding at ties, every truncation, false headers, and values at the limits.
