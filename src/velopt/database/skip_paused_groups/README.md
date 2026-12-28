# Groups first, then their items

`database.skip_paused_groups`

## Problem

Items of many groups (customers, projects, printers) wait in one queue, and a group can be paused. A
claim takes the oldest waiting item of a group that is open. The usual query walks through the
waiting items by age and tests each one's group. A paused group with a long backlog sits at the
front of that walk, and every single claim steps over all of it.

## When to use it

- The condition that excludes items belongs to their group, not to the item.
- There are few groups compared with waiting items.

## Approach

Turn the question round. Begin with the small table of groups, leave out the paused ones, let an
index name the oldest waiting item of each open group, and take the oldest of those.

## Baseline implementation

[baseline.py](baseline.py) joins items with groups, orders by age and takes the first. It has an
index on the waiting items by age.

## Optimized implementation

[optimized.py](optimized.py) claims with one `UPDATE ... RETURNING`. Its inner query asks for
`min(id)` per open group, a single search in the partial index `(group_name, id) WHERE state =
'waiting'`, and for the smallest of the results. The claimed item is the same one as in the
baseline.

## Usage

```python
import sqlite3

from velopt.database import claim_next_active, create_group_queue

connection = sqlite3.connect(":memory:")
create_group_queue(connection)
with connection:
    connection.execute("INSERT INTO work_group (name, paused) VALUES ('acme', 1), ('bolt', 0)")
    connection.executemany(
        "INSERT INTO work_item (group_name, payload) VALUES (?, ?)",
        [("acme", "first"), ("bolt", "second"), ("acme", "third")],
    )
print(claim_next_active(connection))  # bolt's item, although acme's is older
with connection:
    connection.execute("UPDATE work_group SET paused = 0 WHERE name = 'acme'")
print(claim_next_active(connection))  # acme's first item
connection.close()
```

## Benchmark

```bash
velopt bench database.skip_paused_groups --quick
```

Ten claims from a queue whose oldest items belong to paused groups. The claimed items must be equal.
`vm_steps` counts the instructions the database executed.

## Time complexity

O(groups × log items) for a claim, against O(waiting items of paused groups in front).

## Space complexity

One partial index entry for each waiting item.

## Trade-offs

- **When nothing is paused the walk by age is faster**: its first item is the answer, while this one
  still looks at every open group.
- With as many groups as items there is no small side to begin with. Then store "may be claimed" on
  the item and index that, at the price of updating a group's items when it is paused.
- The order is strictly by age. If each group should get its turn, order the groups by the time of
  their last claim instead.

## Limitations

- An item whose group has no row in `work_group` is never claimed. The foreign key prevents that if
  `PRAGMA foreign_keys` is on.
- There is no lease: an item whose worker dies stays `running`. `database.skip_locked_queue` shows
  how to add one.
- `claim_next_active` commits, unless it is called inside a transaction. SQLite lets one writer in
  at a time; a claim that waits longer than the connection's timeout raises
  `sqlite3.OperationalError`.
- One connection per thread. SQLite 3.35 or newer, for `RETURNING`.
- In PostgreSQL add `FOR UPDATE SKIP LOCKED` to the inner search, and try the next group when a
  group's first item is locked.

## Tests

`tests/database/skip_paused_groups` runs random pauses, openings, inserts and claims against the
baseline and expects the same items; checks that the backlog of an opened group comes next, that
threads never get the same item, and that the work of a claim does not grow with the paused items.
