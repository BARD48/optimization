# Overlapping time windows

`io.overlap_window`

## Problem

A program follows a table, a mailbox or a feed by time: "give me everything newer than the last
item". A row whose time was set early and which was committed late appears *behind* that position.
It is never read, and nobody gets an error.

## When to use it

- The source can only be asked by time, and items may become visible a little out of order: slow
  transactions, several writers, clocks that differ slightly, delayed delivery.
- Handling an item twice is wrong or expensive, so that reading a little more is not enough by
  itself.

## Approach

Start each window some time before the last one ended, and remember the ids handled inside that
overlap. The first part finds late items, the second keeps the others from being handled again.

## Baseline implementation

[baseline.py](baseline.py), `LastTimeCursor`, keeps the time of the newest item and nothing else.
`RememberEverything` is the safe alternative: read the whole source each time and keep all ids.

## Optimized implementation

[optimized.py](optimized.py), `OverlapCursor`:

1. A window asks for items from `since`, which is the position minus the overlap.
2. `claim(key, time)` says whether an item has to be handled; `done(key, time)` remembers it.
3. The position moves only when the window's block ends without an error and with every claimed item
   done. After an error the same window is read again, without the items that were done.
4. Then ids older than the new `since` are forgotten: no later window can return them.
5. `since` never moves back. After a restart with a longer overlap, what was already forgotten is
   not handed out again.

## Usage

```python
import json

from velopt.io import OverlapCursor

rows = [("a", 10.0), ("b", 12.0)]


def changed_since(since):  # stands for: SELECT id, changed_at ... WHERE changed_at >= since
    return [row for row in rows if since is None or row[1] >= since]


cursor = OverlapCursor(overlap=5.0)
for _ in range(2):
    with cursor.window() as window:
        for key, time in changed_since(window.since):
            if window.claim(key, time):
                print("handle", key)
                window.done(key, time)
    rows.append(("c", 11.0))  # committed late, dated before b

saved = json.dumps(cursor.state())
cursor = OverlapCursor(overlap=5.0, state=json.loads(saved))
```

| Argument | Meaning |
|---|---|
| `overlap` | how much later than its own time an item may appear, in the unit of the times |
| `start` | skip everything before this time |
| `state` | continue from a saved `state()` |
| `window(now=...)` | an item dated later than `now` does not move the position beyond `now` |

## Benchmark

```bash
velopt bench io.overlap_window --quick
```

A source grows while three cursors poll it; one row in ten appears late. `missed` counts rows that
were never handled, `rows_read` what the source returned, `ids_kept` what is remembered at the end.
The first variant is quick because it misses rows, so time is not the point here.

## Time complexity

Each window reads the new items and those of the overlap; each costs one lookup.

## Space complexity

One id and time for each item inside the overlap. While windows fail, ids of the finished items add
up until one succeeds.

## Trade-offs

- Every poll reads the overlap again. With frequent polls and a long overlap, most of what is read
  is known already.
- If the source offers a sequence number that follows the order of commits, or a change feed, use
  that instead: it needs no overlap.
- If handling an item twice does no harm, the overlap alone is enough and no ids are needed.

## Limitations

- **An item that appears later than the overlap is not handled.** If the source still returns it,
  `too_late` counts it, together with old items the source returns although they were not asked for.
  Run a full comparison now and then if that must not happen.
- Read the whole window, page by page if necessary. If only the first page is read and the overlap
  holds more than a page, the cursor stays where it is.
- An item that always fails keeps the position in place. Give it up on purpose: store it elsewhere
  and call `done`.
- Between handling an item and saving `state()` a crash repeats that item. Save the state together
  with the effect, in one transaction, if that matters.
- A handled key with a later time is a new change and is handled again; an earlier time is not.
- `ValueError` for a bad overlap, state or time, and for `done` without `claim`. `RuntimeError` for
  a second open window or a window used after its end.
- `claim` and `done` are safe for threads and never wait, so they can be called from async code.

## Tests

`tests/io/overlap_window` covers rows that commit out of order, the exact reach of the overlap,
random delays with failures and restarts, items that were not done, forgetting, dates in the
future, threads and misuse.
