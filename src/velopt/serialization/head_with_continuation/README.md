# Head with continuation

`serialization.head_with_continuation`

## Problem

A response carries the results of several calls and may only have a certain size: a message, a page,
the input of a language model. One of the results is huge and fills it alone. If every result is cut
to the same length instead, small ones are cut needlessly, and nobody sees that something is missing.

## When to use it

- Several results share one bounded response and their sizes differ a lot.
- The reader often needs only the beginning, but must be able to get at the rest.

## Approach

Cut the largest results first, only as far as needed, all to the same height. Say at each cut how
large the whole is and give a handle with which the reader can go on. Keep the rest in memory until
the conversation ends.

## Baseline implementation

[baseline.py](baseline.py) sends everything, or, with a budget, the same silent share of each result.

## Optimized implementation

[optimized.py](optimized.py):

1. `fit` finds the height at which all results fit the budget if every larger one is cut to it.
   Smaller results are passed on as they are.
2. A cut result is an `Excerpt`: its text, its position in bytes, the size of the whole and a handle.
   As a string it ends with a note that says all this. The note counts towards the budget.
3. Cuts are made in UTF-8 bytes and moved back to the beginning of a character.
4. The bytes after the cut are kept. A handle is a random token and a position, so it can be read
   again, and each piece carries the handle of the next one.
5. `max_stored` limits what is kept. Nothing is thrown out for something new. If there is no room,
   the result is cut without a handle and the note says that the rest was not kept.

## Usage

```python
from velopt.serialization import Continuations

results = ["42", "row;" * 5000, "nothing found"]
with Continuations() as conversation:  # one per session, never shared between users
    excerpts = conversation.fit(results, budget=400)
    print("\n---\n".join(str(excerpt)[-90:] for excerpt in excerpts))

    handle = excerpts[1].handle  # comes back from the reader
    more = conversation.read(handle, budget=1000)
    print(more.start, more.end, more.size)
```

Run the example with `velopt demo serialization.head_with_continuation`.

## Benchmark

```bash
velopt bench serialization.head_with_continuation --quick
```

Before the variants count as equal, every result is read to its end through the handles and compared
with the original. The figure to look at is `response_bytes`.

## Time complexity

`fit`: O(n + r log r) for n bytes in r results. `read`: O(bytes returned).

## Space complexity

The bytes behind the cuts, at most `max_stored`, until `close`.

## Trade-offs

- Each step of reading on is another round trip. If readers always need everything, send it in a
  stream or as a file.
- The rest is kept although it is often never read. If a result can be produced again cheaply and
  identically, hand out positions in it instead.
- The first bytes are not always the best ones. For a table or a log, a summary may serve better.

## Limitations

- The state is in the memory of one process. After a restart, or in another replica, handles are
  unknown.
- `UnknownHandle` is raised for a handle that is foreign, changed or expired. A valid handle is the
  only protection of the rest, so keep one object per user or session.
- `ValueError` if the budget cannot hold the shortest excerpt of each result that must be cut;
  nothing is kept then. Separators between the results are not counted.
- A cut never splits a character, but can separate an accent from its letter, and it ignores the
  structure: half a JSON document is not JSON.
- Without `close` the memory is held as long as the object lives. After it, `fit` raises
  `RuntimeError` for anything that would have to be cut.
- Thread-safe, and nothing blocks.

## Tests

`tests/serialization/head_with_continuation` reads random texts with characters of one to four bytes
back through random budgets, checks the budget to the byte, which results are cut, the limit on what
is kept, changed and foreign handles, and threads.
