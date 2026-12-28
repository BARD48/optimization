# Outcome ledger

`reliability.outcome_ledger`

## Problem

Each request writes a line with its duration and cost when it is finished. The sum of these lines is
less than the bill. Requests that were cancelled, ran into a time limit, or ended with the process
have used the same paid services, but never came to the last line. Nobody knows how many there are.

## When to use it

- Requests cost money or quota, and may end in the middle.
- You need to know what is running now, and how much of it nobody waits for any more.

## Approach

Open an entry when the work starts and close it when it ends. An entry can be missing its end, but
it cannot be missing. The database decides which of several ends was the first.

## Baseline implementation

[baseline.py](baseline.py) writes one row at the end of each request that gets there.

## Optimized implementation

[optimized.py](optimized.py):

1. `ledger.open(what)` writes the entry. `add_cost()` adds to it as soon as cost arises, not at the
   end.
2. The end of the `with` block closes it as `done`, `failed`, `abandoned` (cancelled, or a stream
   that was closed early) or `cut` (time limit, or the end of the process).
3. Closing changes the row only if it is still open. Of a time limit, a cancellation and a normal
   end at the same moment, one wins, and `close()` tells whether it was yours.
4. `caller_left()` marks work that goes on although its caller is gone. `running()` is the gauge of
   all open work and of this part. When such work ends, it counts as `abandoned`.
5. A process that dies leaves its entries open. When it is started again under the same `instance`
   name, they are closed as `cut` and listed in `found_open`.
6. `totals()` has number and cost for each outcome and for open work. Together, that is everything
   that was started.

## Usage

```python
from velopt.reliability import OutcomeLedger

ledger = OutcomeLedger("ledger.sqlite", instance="worker-1")
if ledger.found_open:
    print("cut by the last stop:", ledger.found_open)


def answer(question):
    with ledger.open(question) as entry:
        for word in ("a", "long", "answer"):
            entry.add_cost(2)
            yield word


print(list(answer("first")))
reader = answer("second")
next(reader)
print(ledger.running())
reader.close()  # the reader goes away
print(ledger.totals())
ledger.close()
```

## Benchmark

```bash
velopt bench reliability.outcome_ledger --quick
```

Requests of which some fail, are cancelled, run out of time or die with their process. Compare how
many requests and how much of the cost are in the books. The time shows the price of the additional
writes, as the requests themselves take no time here.

## Time complexity

One short write when an entry is opened, one for each cost, one when it is closed. `running()` reads
only open entries, `totals()` reads all that are kept.

## Space complexity

One row for each request until `forget()` deletes it. Open ones are never deleted.

## Trade-offs

- Several writes for each request instead of one. For very short and cheap requests, a counter for
  each outcome is enough.
- The ledger is in the path of the request: if it cannot be written, `open()` raises, and the
  request does not start. Catch `sqlite3.Error` if an answer is worth more than its entry.
- `found_open` finds what a dead process has left only at its next start. Until then, `running()`
  counts it.

## Limitations

- Two living processes with the same `instance` name would close each other's entries.
- What a dead process has cost after its last `add_cost()` is unknown.
- After a power failure the last writes may be missing. The crash of a process loses nothing.
- A time limit outside of the `with` block looks like a cancellation from within: `abandoned`. Put
  the limit inside to get `cut`.
- A generator that is never started opens no entry. To book it earlier, call `open()` before and
  use the entry inside.
- If the ledger fails while an exception is on its way, the exception is kept and the entry stays
  open. Without one, `sqlite3.Error` is raised.
- Thread-safe, and for the processes of one machine. In an event loop, each write blocks it for a
  short time.

## Tests

`tests/reliability/outcome_ledger` covers every kind of end, closes from many threads at once,
streams that are read in part, cancelled and limited tasks, late cost, clocks that are set back, a
broken file, and a process that dies.
