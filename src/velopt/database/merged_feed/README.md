# One feed over several sources with a position for each

`database.merged_feed`

## Problem

One list ordered by time shows records of several tables or services that no single query can join:
an activity feed, an inbox, an audit view. Paging by offset makes every page read all sources from
the start, and a new entry shifts all later pages. One shared position, such as the time of the last
entry, repeats or skips entries with equal times, and skips those of a source that was silent for a
page.

## When to use it

- The sources cannot be joined: other databases, services, or tables too different for one query.
- The list is read page by page, forwards.
- Every source can answer "the first rows after this time and key", sorted, with an index.

## Approach

Read from every source at most one page with its own keyset condition, merge the sorted answers in a
fixed order (time, then source, then key), and return the page with one token. The token holds, for
every source, time and key of the last entry of it that was shown. What was read but not shown keeps
its old place and comes again.

## Baseline implementation

[baseline.py](baseline.py) asks every source for all rows up to the end of the wanted page, sorts
them and cuts the page out.

## Optimized implementation

[optimized.py](optimized.py), `MergedFeed`:

1. A `FeedSource` has `fetch(filters, after, limit, descending)` and, if wanted, `matches(filters)`.
2. Filters go down to every source. A source that cannot match is not asked.
3. The token carries a digest of filters, direction and names of the sources. A token used with
   another filter or set of sources, or a damaged one, raises `FeedTokenError`.
4. A source that raises `SourceUnavailable` or `OSError` is listed in `FeedPage.missing`. The page
   does not claim to be complete, the place of the source is kept, and `next` is given.
5. Rows that are not sorted or not after the place raise `ValueError`: they would repeat or lose
   entries without a sign.

## Usage

```python
from velopt.database import FeedSource, MergedFeed


def source(rows):
    def fetch(filters, after, limit, descending):
        ordered = sorted(rows, reverse=descending)
        if after is not None:
            ordered = [r for r in ordered if (r[:2] < after if descending else r[:2] > after)]
        return ordered[:limit]

    return FeedSource(fetch)


feed = MergedFeed(
    {
        "mail": source([(3, 1, "letter"), (8, 2, "reply")]),
        "chat": source([(5, 1, "hello"), (8, 2, "bye")]),
    }
)
first = feed.page(size=3)
print([entry.value for entry in first.entries])
print([entry.value for entry in feed.page(size=3, token=first.next).entries])
```

In a real source the condition and the order are SQL; [example.py](example.py) shows them. Run it
with `velopt demo database.merged_feed`.

## Benchmark

```bash
velopt bench database.merged_feed --quick
```

Pages of twenty from three tables, one after the other. `rows_read` counts what the sources
returned. For the first page alone both ways read the same, and the token is work for nothing.

## Time complexity

For a page: one indexed query of at most `size + 1` rows per source, and O(size × log sources) to
merge. It does not grow with the depth. By offset, page `n` reads up to `n × size` rows per source.

## Space complexity

At most `size + 1` rows per source for one page. The token grows with the number of sources.

## Trade-offs

- Rows read and not shown are read again: with k sources up to k pages are read for one. A small
  buffer per reader could avoid that; it is not part of this, because the server then holds state.
- The sources are asked one after the other. Slow services can be asked side by side inside your
  own code; this module does not do it.
- There is no way back and no page number.
- For tables of one database that have the same columns, one `UNION ALL` query may do:
  see `database.keyset_pages` and `database.split_or`.

## Limitations

- **Entries written during a walk.** One that lies after the place of its source is shown, even if
  that puts it above entries already shown. One that lies before that place is not shown in this
  walk: newest first, that is every new entry; oldest first, every late arrival with an old time.
  A source that has shown nothing yet has no place, so all it holds is still to come, new or old.
- **A source that was unavailable** returns later with entries that belong further up. They are
  shown then, out of order. Nothing is lost.
- A source that does not answer and does not raise is waited for. Set time limits in `fetch`.
- An entry whose time changes during a walk can be seen twice or not at all.
- The token is readable and not signed. It selects places, not permissions: put access rules into
  the filters that your server sets, never into what the reader sends.
- A source that is added or removed makes all tokens invalid.
- Text is ordered by code points. A column with another collation gives rows in another order, which
  raises `ValueError` where it shows.

## Tests

`tests/database/merged_feed` walks random SQLite tables and lists with page sizes from 1 and equal
times across sources and compares with a full sort; inserts between pages; lets a source fail for a
page; checks late arrivals, filters, sources that are not asked, damaged and foreign tokens, and
sources that break their contract.
