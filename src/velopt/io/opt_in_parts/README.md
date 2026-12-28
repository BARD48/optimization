# Heavy parts on request

`io.opt_in_parts`

## Problem

An answer has small fields that everybody reads and heavy ones that few need: a drawing, a full
history, a long text. The producer builds, sends and logs all of them for every caller, and most
callers throw them away.

## When to use it

- Some parts of an answer cost much more to build or to send than the rest.
- Most callers do not use them, and the producer cannot know who does.
- The request can be extended by an optional field.

## Approach

Let the request name the heavy parts it needs. Build only these. Tell the caller what was left out,
so that nobody takes a missing part for an empty one.

## Baseline implementation

[baseline.py](baseline.py) builds everything for every caller.

## Optimized implementation

[optimized.py](optimized.py) takes the parts as functions, in two groups: those that always belong
to the answer, and the optional ones.

- The names are checked first. A wrong name is an error with the list of the right ones, and nothing
  has been built by then. Ignoring it would look like a part that does not exist for this item.
- A request that says nothing is one of a caller from before the choice existed. It gets everything,
  so nobody breaks. A new caller sends an empty list for the light answer.
- The parts come in the order of the producer, whatever the order in the request. So the same choice
  gives the same bytes, which matters if answers are stored.

## Usage

```python
from velopt.io import UnknownPart, requested_parts

rows = [3, 1, 2]
always = {"title": lambda: "Report", "count": lambda: len(rows)}
optional = {"rows": lambda: rows, "drawing": lambda: "\n".join("#" * n for n in rows)}

light = requested_parts(always, optional, "")
assert light.parts == {"title": "Report", "count": 3}
assert light.left_out == ("rows", "drawing")
assert requested_parts(always, optional, "rows").parts["rows"] == [3, 1, 2]
assert "drawing" in requested_parts(always, optional).parts  # a caller that names nothing

try:
    requested_parts(always, optional, "row")
except UnknownPart as error:
    assert "rows, drawing" in str(error)
```

## Benchmark

```bash
velopt bench io.opt_in_parts --quick
```

Callers of a report, most of which read only its title and its size. Building, writing and reading
the answers is timed; no network is involved. What each caller reads must be equal.
`parts_built` and `bytes_sent` show the work that was saved.

## Time complexity

O(p + q) for p parts and q names, and the time of the builders that are called.

## Space complexity

That of the parts that are built.

## Trade-offs

- If nearly all callers need nearly everything, there is one more argument and nothing is saved.
- A second request for a part that was left out costs a round trip. Parts that are always used
  together should be one part.
- Every combination of names is an answer of its own for a cache. Keep the number of optional parts
  small, and put the names into the key.
- As long as old callers do not change, they pay for everything. Count the requests without names,
  and change the default when none are left.

## Limitations

- Work that two builders share is done twice, unless they share it, for example by
  `functools.cached_property` on an object they both use.
- The builders are called one after another in the thread of the caller. For coroutine functions the
  parts are coroutines, which the caller has to await.
- An error in one builder is an error of the whole answer.
- A name with a comma cannot be asked for in a string, only in a list.
- Who may see a part is a question of its own; a name in the request is no permission.
- No state is kept, so threads may call it at the same time.

## Tests

`tests/io/opt_in_parts` checks for all combinations of parts that exactly the named ones are built,
once each and in the order of the producer, that a request without names equals the baseline, and
that wrong names and wrong declarations are refused before anything is built.
