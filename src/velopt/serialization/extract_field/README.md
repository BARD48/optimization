# Reading one member of a large JSON object

`serialization.extract_field`

## Problem

An answer of several megabytes arrives, and the program needs one small member of it: a count, a
status, the id of the next page. Decoding the document builds an object for each number in it, and
all but one member are thrown away at once.

## When to use it

- The document is large and mostly numbers: vectors, measurements, coordinates.
- One top-level member is wanted, and the program does not read the rest.
- The document must still be valid as a whole. If damage may go unnoticed, a text search would be
  enough, and it would sometimes be wrong.

## Approach

Converting decimal digits to a float is the expensive part of reading such a document; checking
the grammar is not. The standard decoder calls a hook for each number. With a hook that returns a
constant it checks everything and converts nothing.

## Baseline implementation

[baseline.py](baseline.py) is `json.loads(data)[name]` with clear errors for a document that is not
an object and for a missing member.

## Optimized implementation

[optimized.py](optimized.py):

1. Walks over the top-level members. One regular expression reads a member's name, and one call of
   the C decoder reads its value and says where it ends.
2. Values of other members go through a decoder whose number hooks are a C function that returns a
   constant. The wanted member goes through the ordinary decoder. If the name comes again, the
   later value wins, as in `json.loads`.
3. Because the parser itself finds each member's end, a name inside a string or a nested object is
   never mistaken for the wanted one.
4. Anything unusual ends the walk and goes to `json.loads`: damage, a name written with escapes, an
   integer with more digits than Python accepts, or an object of many small members. So the errors
   are those of `json.loads`, with the same message and position.

## Usage

```python
from velopt.serialization import FieldError, extract_field

answer = b'{"items": [[0.25, 0.5], [1.5, 2.0]], "usage": {"units": 14}}'
assert extract_field(answer, "usage") == {"units": 14}
assert extract_field(answer, "error", default=None) is None

try:
    extract_field(answer, "error")
except FieldError as error:
    print(error)
```

| Argument | Meaning |
|---|---|
| `data` | `bytes` or `bytearray` in UTF-8, or `str` |
| `name` | the member's name, after escapes are resolved |
| `default` | returned when the member is missing; without it, `FieldError` is raised |

Run the example with `velopt demo serialization.extract_field`.

## Benchmark

```bash
velopt bench serialization.extract_field --quick
```

Both variants read the same member, and the values are compared before anything is timed. Three data
sets are mostly numbers. The fourth, `text`, holds few numbers and shows the case with little to
save.

## Time complexity

O(n) in the length of the document, as for the baseline, with a smaller constant for each number.

## Space complexity

The lists and strings of the skipped members are still built, one top-level member at a time, and
dropped. Their numbers are not. The baseline holds the whole document's objects at once.

Bytes are first decoded into a text, which is a second copy of the document, here as in
`json.loads`. A parser that reads the bytes as they are avoids that copy.

## Trade-offs

- With few numbers in the document there is little to gain: strings and objects are built either
  way.
- For small documents, and for objects of many short members, the plain parser is quicker. The
  function notices both and uses it, at the price of the few members it has already read.
- A damaged document is read twice: once up to the damage, and again to get the exact error.
- If you need several members, decode the document once.

## Limitations

- Top-level members only.
- Bytes mean strict UTF-8. `json.loads` also guesses UTF-16 and UTF-32, accepts a byte order mark
  in bytes and lets encoded surrogates pass; this function refuses all of them. Decode such input
  yourself and pass a `str`.
- `ValueError` covers all kinds of damage: `json.JSONDecodeError`, `UnicodeDecodeError`, an integer
  with too many digits, and `FieldError`. Very deep nesting raises `RecursionError`, as
  `json.loads` does.
- It does not wait, and it shares no state, so threads can call it at the same time. On an event
  loop, move very large documents to a thread.

## Tests

`tests/serialization/extract_field` compares the answer and the error with `json.loads` for escaped,
nested and repeated names, every truncation of a document, random damage, bad UTF-8, trailing text,
special numbers, integers around Python's digit limit and deep nesting.
