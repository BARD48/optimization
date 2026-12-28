# No foreign wait in a transaction

`measurement.no_foreign_wait`

## Problem

A function opens a transaction, asks a payment service, and writes the answer. While the service
takes two seconds, the transaction holds its connection and its row locks. Twenty such requests
empty the pool, and requests that only wanted to read stand in line. If the function also asks the
same pool for a second connection, all of them can wait for each other for ever.

## When to use it

- Database work goes through a pool that is smaller than the number of requests.
- The code uses `with conn.transaction():` or something like it.
- The rule "no waiting for others inside of a transaction" exists, and is only checked by eye.

## Approach

Read the source as a syntax tree. In every transaction block, look at each place that waits. Only
the transaction's own objects may be waited for. Let the build fail on anything else, with file and
line.

## Baseline implementation

[baseline.py](baseline.py) searches the text for a few slow calls below a line with `transaction(`.

## Optimized implementation

[optimized.py](optimized.py), the function `find_waits_in_transactions`:

1. Follows imports and simple assignments, so `from time import sleep as nap` and `tx =
   conn.begin()` are understood.
2. A `with` on a call named `transaction`, `begin`, `begin_nested` or `atomic` opens a block. Items
   after it in the same line are already inside.
3. In a block, `await`, `async for` and `async with` must use the connection, the name after `as`,
   or what comes from them. `asyncio.wait_for` and `shield` are judged by what they are given.
4. Ordinary calls count if they are known to block, or get a lock or another connection.
5. Functions defined inside of a block are looked at on their own: they do not run there.

## Usage

```python
from velopt.measurement import find_waits_in_transactions

source = """
async def save(conn, client, audit):
    async with conn.transaction():
        await conn.execute("UPDATE item SET state = 1")
        await client.post("https://example.org/hook")
        await audit.write("saved")
"""
for wait in find_waits_in_transactions(source, "save.py", allowed=["audit"]):
    print(wait)
```

In a build, copy `optimized.py` and run `python optimized.py --allow audit src`. It prints every
place and exits with 1 if there is any.

| Argument | Meaning |
|---|---|
| `allowed` | names that may be waited for; `audit` includes `audit.write` |
| `transactions` | names of calls that open a transaction |
| `blocking` | ordinary calls that wait, by module or full name |

## Benchmark

```bash
velopt bench measurement.no_foreign_wait --quick
```

Generated modules with planted waits. Both checks must find the plain ones; `missed` and
`false_alarms` count the errors with the others.

## Time complexity

O(size of the source).

## Space complexity

O(size of the largest file) for its tree.

## Trade-offs

- A function that gets the connection as an argument is foreign too, because nobody knows what else
  it waits for. Look at it once and allow it by name.
- It stops the build for a rule. Begin with a list of the present findings, or allow them, and
  forbid new ones.
- Measuring how long transactions stay open finds slow code of any kind, but only when it runs.

## Limitations

- **Only what the tree shows.** A wait inside of an ordinary function that is called in the block is
  not seen unless its name is in `blocking`.
- Transactions that are opened and closed by separate statements, or by a decorator, are not
  recognised.
- An object whose name was assigned in a complicated way counts as foreign. That gives a false
  alarm, not a gap.
- A pool that offers `transaction()` itself is taken for the owner, so `await pool.fetch()` in its
  block passes, although it uses another connection. `pool.acquire()` is found.
- Every call from a module in `blocking` is reported, also one that only builds an object, such as
  `requests.Request()`. Put such names into `allowed`.
- `SyntaxError` for source this Python cannot parse. The code is never imported or run.
- A pure function; safe for threads.

## Tests

`tests/measurement/no_foreign_wait` has a table of harmless and forbidden snippets: aliases, several
items, nested functions and transactions, comprehensions, second connections, wrappers and plain
calls, and runs the command on files.
