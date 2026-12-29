# Who left the resource busy?

`measurement.abandoned_resources`

## Problem

Connections or slots of a pool stay busy after their users are gone. The pool can count them, but it
cannot say which path did it, and the path is one of hundreds.

## When to use it

- A pool runs full over hours and nothing in the logs explains it.
- A soak test ends with resources that are still busy.
- You suspect cancellations, timeouts or an error branch, but not which.

## Approach

For a diagnostic run, wrap acquire and release. Tag each resource with the task or thread that last
took it, and keep a short history of what happened to it. Note from where each task was cancelled.
Look from time to time for resources that are busy although their owner has ended, and group them by
what they have in common.

## Baseline implementation

[baseline.py](baseline.py) reports every resource that was held longer than a limit. It accuses
long jobs, and gives one line for each resource.

## Optimized implementation

[optimized.py](optimized.py):

1. `instrument` replaces acquire and release on one pool object. Arguments, results and errors pass
   through unchanged.
2. The owner is the current task, or outside of an event loop the current thread.
3. A release that raises or is cancelled is noted, and the resource stays busy. A release that
   returns after somebody else has taken the resource changes nothing.
4. `note_cancels` installs a task factory whose tasks record the call stack of every `cancel`.
5. `check` finds busy resources whose owner ended at least `grace` seconds before. Each is counted
   once. The grace time spares a resource that is being handed to another task.
6. Findings are grouped by the state of the owner, the history of the lease and the stacks.
7. Only weak references are held. `remove` restores the pool and the task factory.

## Usage

```python
import asyncio

from velopt.measurement import LeaseWatch


class Connection:
    pass


class Pool:
    def __init__(self):
        self.free, self.busy = [Connection(), Connection()], set()

    async def acquire(self):
        connection = self.free.pop()
        self.busy.add(connection)
        return connection

    async def release(self, connection):
        self.busy.discard(connection)
        self.free.append(connection)


async def forgetful(pool):
    await pool.acquire()


async def main():
    pool = Pool()
    with LeaseWatch(grace=0) as watch:
        watch.instrument(pool)
        watch.note_cancels()
        await asyncio.create_task(forgetful(pool))
        watch.check()
        for cause in watch.causes():
            print(cause.count, cause.state, cause.lease, cause.taken_at[0])


asyncio.run(main())
```

In a long run start `asyncio.create_task(watch.watch(10))` and print `causes()` at the end. Where
ownership passes on purpose, say so with `handed_over(resource, to=task)`.

## Benchmark

```bash
velopt bench measurement.abandoned_resources --quick
```

Requests take connections; some forget them after an error, some are cancelled during the release,
and a few long jobs hold theirs rightly. Both variants see the same losses. `false_alarms` and
`lines_to_read` show what has to be sorted out by hand afterwards.

## Time complexity

O(`depth`) for each acquire, release and cancel. O(living resources) for a check.

## Space complexity

One record with a bounded history for each living resource, and at most `max_causes` causes.

## Trade-offs

- It reads call stacks at every acquire. Use it to find a leak, then remove it.
- It only diagnoses. To make a release happen whatever path is taken, see
  [guarded_slots](../../reliability/guarded_slots/README.md) and
  [shielded_acquire](../../concurrency/shielded_acquire/README.md).
- To count how many objects of a kind exist, without their users, see
  [live_objects](../live_objects/README.md). For tasks that nobody awaits, see
  [owned_tasks](../../concurrency/owned_tasks/README.md).

## Limitations

- A resource that is granted inside acquire and lost before acquire returns is never seen: the
  wrapper learns of a resource only when it is returned. A sweep of cancellations finds that.
- An owner that never ends is never reported: a worker task that lives for ever, or a thread of a
  thread pool.
- A resource that a finished task passed on without `handed_over` is reported although it is in use.
- Only tasks made after `note_cancels` carry cancel stacks. It refuses a loop that already has a
  task factory. A cancel from a `TaskGroup` or a timeout shows the frames of asyncio.
- Each resource must be a separate object that can be referenced weakly. Others pass through and
  count in `unwatched`.
- A pool whose acquire is a context manager is not wrapped. Call `taken` and `released` yourself.
- How a task ended is not read, so that the loop still reports errors that nobody looked at.

## Tests

`tests/measurement/abandoned_resources` produces leaks by error, cancellation and failing release,
checks the grace time, hand-over, one report for each lease, grouping, threads, that resources and
tasks end as early as without the watch, the bounds, and that removing restores everything.
