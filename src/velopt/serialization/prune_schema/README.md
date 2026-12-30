# Pruning a JSON Schema

`serialization.prune_schema`

## Problem

A schema that a program generates from its classes has a title for every field, examples, comments, and
definitions left over from other types. When the schema goes along with every request, as tool descriptions
do, all of that is written, sent and read each time, and it decides nothing.

## When to use it

- A schema is sent often or stored many times.
- It was made by a generator, so titles only repeat the names of the fields.
- The receiver charges for, or limits, the size of a request.

## Approach

Walk over the schema once, when it is registered. Leave out keywords that only describe, but only where a
keyword can stand: the same word can be the name of a property or a piece of data. Then keep only the
definitions that some reference reaches.

## Baseline implementation

[baseline.py](baseline.py) sends the schema as it was generated.

## Optimized implementation

[optimized.py](optimized.py):

1. Copies the schema without the dropped keywords. Below `properties` and `$defs` the names are the user's
   and stay. Below `enum`, `const` and `default` there is data and it stays, too.
2. Follows the references from the root, through definitions, to all definitions they reach. The rest is
   left out.
3. Is careful where it cannot be sure. If a reference uses an anchor, an identifier or another document,
   all definitions stay. A keyword that a reference leads through stays as well.

## Usage

```python
from velopt.serialization import prune_schema

schema = {
    "title": "User",
    "type": "object",
    "properties": {"title": {"title": "Title", "type": "string"}},
    "$defs": {"Unused": {"type": "null"}},
}
assert prune_schema(schema) == {
    "type": "object",
    "properties": {"title": {"type": "string"}},
}
```

`drop` chooses the keywords: any of `velopt.serialization.ANNOTATIONS`, and names that begin with `x-`.

Run the example with `velopt demo serialization.prune_schema`.

## Benchmark

```bash
velopt bench serialization.prune_schema --quick
```

The point is the size of a request, which is reported. A small validator checks that both schemas accept
and refuse the same samples. The time covers one registration and some requests.

## Time complexity

O(n) in the size of the schema, once. Each later request writes a smaller schema.

## Space complexity

One copy of the schema.

## Trade-offs

- With a schema that is sent only once, there is nothing to win.
- Descriptions are kept by default, because readers of a schema use them, and models in particular. Drop
  them only if nobody reads them.
- Error messages of some validators show titles. They will be poorer.

## Limitations

- Definitions are only removed from `$defs` and `definitions` at the top of the schema.
- Repeated definitions with different names are not merged.
- Unknown keywords are copied as they are, including any schema inside them.
- `ValueError` is raised if `drop` names a keyword that can decide what is valid.
- Very deeply nested schemas raise `RecursionError`.
- The input is not changed, and no state is shared between calls.

## Tests

`tests/serialization/prune_schema` compares verdicts of a small validator before and after, and covers
properties named like keywords, data that looks like a schema, chains and circles of references, escaped
names, anchors, both kinds of definitions, and an unchanged input.
