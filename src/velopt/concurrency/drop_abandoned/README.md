# Drop abandoned work

`concurrency.drop_abandoned`

## Problem

A caller puts a job into a queue and waits. After a while it gives up: its time is over, the browser
tab is closed. The job stays in the queue and is done anyway. Under load that feeds itself. The
workers produce answers for people who have left, so those who are still there wait longer, and
leave too.

## When to use it

- Callers have a timeout or can go away, and jobs may wait longer than that.
- The result is of use only to the caller who asked.
- Queue and callers are in the same process.

## Approach

Connect the entry with its caller. `put` returns a ticket, and a caller who leaves hands it back.
The entry disappears at once, and its place is free for somebody who is still there. Jobs with an
effect of their own are marked, and are done whether or not anybody waits.

## Baseline implementation

[baseline.py](baseline.py) is `queue.Queue` with the same methods. `abandon` does nothing there.

## Optimized implementation

[optimized.py](optimized.py) keeps the entries in an `OrderedDict` from ticket to item:

1. `put` refuses with `queue.Full` when all places are taken; it never blocks.
2. `abandon` deletes the entry in O(1), wherever it stands. If a worker has it already, or if it was
   put in with `keep=True`, nothing changes and the answer is `False`.
3. `get` waits for the oldest entry. Workers never see abandoned ones.
4. `counts` tells how many entries were taken, abandoned, and kept although their caller had left.

## Usage

```python
import asyncio
from concurrent.futures import Future
from velopt.concurrency import AbandonableQueue

queue = AbandonableQueue(max_waiting=100)


async def ask(question):
    answer = Future()
    ticket = queue.put((question, answer))
    try:
        return await asyncio.wrap_future(answer)
    except asyncio.CancelledError:
        queue.abandon(ticket)
        raise


async def main():
    task = asyncio.create_task(ask("anybody there?"))
    await asyncio.sleep(0)
    task.cancel()
    await asyncio.wait([task])
    print(f"{len(queue)} jobs wait, {queue.counts.abandoned} abandoned")


asyncio.run(main())
```

A worker thread calls `queue.get()` in a loop. Run the example with
`velopt demo concurrency.drop_abandoned`.

## Benchmark

```bash
velopt bench concurrency.drop_abandoned --quick
```

More than half of the callers leave before the worker gets to them, and a few jobs must run in any
case. The answers of those who stayed and the list of kept jobs are compared. `jobs_run` shows the
work that was saved.

## Time complexity

O(1) for `put`, `abandon` and `get`.

## Space complexity

O(entries that wait), at most `max_waiting`.

## Trade-offs

- If nobody leaves, it is a slightly slower `queue.Queue`.
- With `concurrent.futures`, cancelling the future of a waiting job already prevents its run. This
  queue is for your own workers, for a limit on waiting jobs that counts only living ones, and for
  jobs that must run regardless.
- Dropping work makes overload bearable, not impossible. If most callers leave, refuse them earlier.

## Limitations

- **Mark everything with a side effect as `keep=True`.** A caller who leaves does not mean "undo".
- A job that has begun is not stopped. `abandon` returns `False` then.
- The caller has to say that it leaves. A process that dies says nothing.
- `queue.Full` and `queue.Empty` are the errors. `get` blocks its thread: on an event loop use
  `timeout=0` or a thread.
- To stop workers, put in one marker for each, with `keep=True`.
- All methods are thread-safe.

## Tests

`tests/concurrency/drop_abandoned` compares with the plain queue, checks that abandoned entries are
never handed out, that their places are free at once, that kept work runs, that every entry is
either taken or abandoned when callers and workers race, all counters, and cancelled tasks.
