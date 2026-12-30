# Thin work items

`memory.thin_work_items`

## Problem

A queue holds references, so it seems to cost nothing. But each reference keeps a whole request
alive, with its body, headers and session, although the worker reads three short fields. The longer
the queue, the more of that waits in memory.

## When to use it

- Items wait in a queue, a batch or a list of tasks, and the worker reads a small part of each.
- The large part is not needed any more once the item is queued.

## Approach

Declare which fields the worker reads. Take these out when the item is queued, together with its
position, and let the original go. Make any other access an error that cannot be overlooked.

## Baseline implementation

[baseline.py](baseline.py) queues the items themselves with their positions.

## Optimized implementation

[optimized.py](optimized.py), `thin(items, fields)`:

1. Reads the declared fields of each mapping or object. A missing field is reported here, with the
   position of the item, and not later in the worker.
2. Returns small `ThinItem` objects in the order of the input. `position` leads back to the original,
   for example to put results in order.
3. A thin item offers its fields as attributes and by key, so the worker stays as it is.
4. Any other field raises `UndeclaredField`. It is no `AttributeError` or `KeyError`, so `getattr`
   with a default or `hasattr` cannot hide it.

## Usage

```python
from velopt.memory import thin

requests = ({"id": n, "text": f"job {n}", "body": bytes(100_000)} for n in range(5))
queue = thin(requests, fields=("id", "text"))  # each body is freed at once

for item in queue:
    print(item.position, item["id"], item.text)
```

Run the example with `velopt demo memory.thin_work_items`.

## Benchmark

```bash
velopt bench memory.thin_work_items --quick
```

Requests with a body and headers are queued, then a worker reads three fields of each. The results
are compared, and `queue_bytes` is what the full queue keeps alive.

## Time complexity

O(items × declared fields) to build. Reading a field searches the short tuple of field names.

## Space complexity

A small object and a tuple for each item, plus the values of the declared fields.

## Trade-offs

- If the caller keeps the original items anyway, the thin ones are an extra and save nothing. The
  saving comes from letting the originals go: pass a generator, or drop your list.
- The list of fields is one more thing to maintain. The error for an undeclared field makes a
  forgotten one visible at the first run.
- For a fixed set of fields, a small dataclass with slots written by hand is as good and gives your
  type checker more to work with.

## Limitations

- Values are kept by reference. If a declared field refers to the whole request, or is a view into
  its body, the request stays alive.
- Changes to the original after queueing are seen only where a value is itself changeable.
- Field names must not begin with `_` or be `position`. A wrong declaration or an item that lacks a
  field raises `ValueError`.
- `UndeclaredField` is a `LookupError`.
- Thin items are read-only and can be read by several threads. They can be pickled if their values
  can.

## Tests

`tests/memory/thin_work_items` covers mappings, objects and positions, proves with weak references
that the originals are freed, and checks undeclared access in every form, pickling and wrong
declarations.
