# Pages that continue after a key

`database.keyset_pages`

## Problem

`LIMIT 50 OFFSET 100000` walks over a hundred thousand rows to return fifty. The deeper the page,
the slower it is. And if a row is inserted or deleted in front while somebody turns pages, all
later rows move: one is shown twice, or one is never shown.

## When to use it

- Lists with "next" and "previous", endless scrolling, exports in pieces, synchronisation.
- Tables that grow while they are read.
- The order is given by columns with an index.

## Approach

Remember where the page ended, as the values of the sort column and of a unique key. The next page is
"the first rows after that place". The index finds the place directly.

## Baseline implementation

[baseline.py](baseline.py) goes through the table with `LIMIT` and `OFFSET`.

## Optimized implementation

[optimized.py](optimized.py):

- `fetch_page` returns a `Page` with rows and two cursors. It reads one row more than asked for to
  know whether there is a next page, without counting.
- The place is compared as a pair, `(day, id) > (?, ?)`, so rows with the same day are neither
  skipped nor repeated. NULL in the sort column is handled by a second condition, joined with
  `UNION ALL`, so that each condition stays one range of the index.
- The way back runs through the index in the other direction and turns the rows around.
- A cursor is JSON in base64 with a checksum of table, order and direction. A cursor from another
  list raises `CursorError` instead of returning a strange page.
- `iter_keyset` walks through all pages.

## Usage

```python
import sqlite3

from velopt.database import fetch_page, iter_keyset

connection = sqlite3.connect(":memory:")
connection.execute("CREATE TABLE news (id INTEGER PRIMARY KEY, day INTEGER, title TEXT)")
connection.execute("CREATE INDEX news_day ON news (day, id)")
connection.executemany(
    "INSERT INTO news (day, title) VALUES (?, ?)", [(n // 2, f"news {n}") for n in range(7)]
)
listing = {"order_by": "day", "key": "id", "size": 3, "descending": True}
page = fetch_page(connection, "news", ["title"], **listing)
print(page.rows, page.previous)
page = fetch_page(connection, "news", ["title"], **listing, cursor=page.next)
print(page.rows)
print(len(list(iter_keyset(connection, "news", ["title"], order_by="day", key="id"))))
connection.close()
```

## Benchmark

```bash
velopt bench database.keyset_pages --quick
```

The last ten pages of a list, fifty rows each. `vm_steps` counts the instructions the database
executed. The larger the data set, the deeper these pages lie.

## Time complexity

O(log rows + page) for each page at any depth, against O(offset + page). For the whole table that is
O(rows) against O(rows² / page).

## Space complexity

One page.

## Trade-offs

- There is no "page 17": a reader can only go on from where he is. For a small table with page
  numbers, `OFFSET` is fine.
- The first pages cost the same both ways, or a little more with cursors, which have to be written
  and read.
- Without an index on the order and the key, every page sorts the table, as `OFFSET` does.
- For one list over several tables or services that no query can join, `database.merged_feed`
  keeps such a place for each source.
- A single long query, `database.batched_cursor`, is faster for reading everything once, but it
  stays open while you work.

## Limitations

- `key` must be unique and must not be NULL. Sort and key columns may hold numbers, text and NULL,
  not BLOBs (`ValueError`).
- A row whose sort value changes during the walk can be seen twice or not at all.
- Filter and page size are not part of the cursor. Change the size as you like; if the filter
  changes, start again.
- Cursors are readable and not signed. They select a place, not permissions: put access rules into
  `where`.
- `where` becomes part of the SQL; pass values in `parameters`.
- An empty page has no cursors, for example when all rows behind a cursor were deleted.
- Text is compared with the collation of the column. Row comparison needs SQLite 3.15.
- Other databases: PostgreSQL and MySQL know the pair comparison. PostgreSQL sorts NULL above all
  values, so there the conditions for NULL are the other way round.

## Tests

`tests/database/keyset_pages` walks forwards and backwards over random rows with ties and NULLs in
both directions and compares with the sorted table; inserts and deletes rows between pages; checks
damaged and foreign cursors; and reads the plan and counts the work of a deep page.
