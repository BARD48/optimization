# Stable parts first

`caching.stable_prefix`

## Problem

Some services keep the work they did for the beginning of a request: a reverse proxy, a compiler
with precompiled headers, a language model with a prompt cache. They can reuse it only as far as the
next request starts with the same bytes. A time stamp in the first line, or options whose members
come in another order each time, make every request look new.

## When to use it

- Requests are long and most of their content is the same from one to the next.
- The receiver reuses work for an equal beginning, and it does not mind the order of the parts.

## Approach

Every part says how often it changes. Those that never change go first, then those that change with
the session, then those of the single request. Equal content is always written as equal bytes.

## Baseline implementation

[baseline.py](baseline.py) writes the parts in the order in which the program collected them, and
mappings in the order in which they were filled.

## Optimized implementation

[optimized.py](optimized.py):

1. `order_parts` sorts by the declared rate: `"constant"`, `"session"`, `"request"`. Parts of the
   same rate keep their order.
2. Parts marked `pinned` are never moved past each other. Turns of a conversation are an example. A
   constant one that follows a volatile one stays behind it.
3. `encode_parts` writes one JSON line for each part, with sorted members and sorted sets, so the
   bytes do not depend on the process or on the order of insertion.
4. `common_prefix` tells how many bytes two requests share from the start. Log it: it shows at once
   when somebody adds a volatile part at the front.

## Usage

```python
from velopt.caching import Part, common_prefix, encode_parts, order_parts


def request(minute, question):
    parts = [
        Part("time", f"10:{minute:02}"),  # changes with every request
        Part("reader", {"units": "metric", "language": "en"}, "session"),
        Part("rules", "Answer in one sentence. " * 20, "constant"),
        Part("question", question),
    ]
    return encode_parts(order_parts(parts))


first, second = request(1, "How far is the moon?"), request(2, "How heavy is it?")
print(common_prefix(first, second), "of", len(second))
```

If you have a format of your own, use `order_parts` alone and join the parts yourself.

Run the example with `velopt demo caching.stable_prefix`.

## Benchmark

```bash
velopt bench caching.stable_prefix --quick
```

A series of requests from two sessions. Each request must hold the same parts with the same content
in both variants. What counts is `repeated_share`: how much of all bytes equals the beginning of
the request before.

## Time complexity

O(p log p) for p parts, and O(n log n) in the worst case for sorting the members of n bytes of
content. `common_prefix` is O(length of the common beginning).

## Space complexity

The encoded request. Ordering adds one small tuple for each part.

## Trade-offs

- Sorting members costs a little time for each request. It pays only if the receiver really reuses
  the beginning; without such a receiver this is pure extra work.
- Round volatile values before you pass them in. A date is equal for a whole day, a time with
  seconds never is.
- The order of the parts can change what a reader of the request makes of them. Pin what depends on
  its place, and check the effect if the reader is a person or a language model.
- One wrong declaration spoils the rest: a "constant" part that changes makes everything behind it
  new. `common_prefix` finds this.
- A last call that must not use tools should still send the same tool definitions and switch their
  use off with the receiver's setting for that. Leaving them out changes the beginning of the request.

## Limitations

- Nothing is cached here; how long a beginning is kept, and from which length, is up to the
  receiver.
- `TypeError` for content that JSON cannot hold, such as dates, for mappings with keys of mixed
  types, and for comparing text with bytes. `ValueError` for an unknown rate, NaN and infinity.
- `1` and `1.0` are written differently, as are a list and the same list in another order.
- Pure functions without state, safe from any thread or task.

## Tests

`tests/caching/stable_prefix` checks random orders, pinned parts, equal bytes across processes with
different hash seeds, content with line breaks, refused content, and compares `common_prefix` with
a plain loop around the edges of its blocks.
