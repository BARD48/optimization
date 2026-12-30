# Owned background tasks

`concurrency.owned_tasks`

## Problem

`asyncio.create_task(job())` without keeping the result is a trap. The loop holds only a weak
reference, so the task may be collected before it ends. If it fails, the error appears late, in a
log line without context, or not at all. And when the service around it stops, it is still running.

## When to use it

- Work is started that nobody awaits: notifications, refreshes, heartbeats.
- One failing job must not end the others, which `asyncio.TaskGroup` would do.
- Shutdown must leave nothing running.

## Approach

Give the tasks an owner that lives as long as they may. It holds them, hears of each end, and ends
those that are left when it closes.

## Baseline implementation

[baseline.py](baseline.py) calls `create_task` and forgets the task.

## Optimized implementation

[optimized.py](optimized.py):

1. `start` puts the task in a set, which keeps it alive. A done callback takes it out again.
2. The same callback reads the error and passes it to `on_error(task, error)`, once per task.
3. The number of running tasks is limited: `TooManyTasks` instead of a slow flood.
4. `aclose`, or leaving `async with`, refuses new tasks, cancels every running one once, and waits
   for their cleanup. Those that remain after `grace` seconds are cancelled a second time.

## Usage

```python
import asyncio

from velopt.concurrency import TaskOwner


async def refresh(name):
    if name == "b":
        raise ConnectionError("away")


async def main():
    failures = []
    async with TaskOwner(on_error=lambda task, error: failures.append(error)) as owner:
        for name in "abc":
            owner.start(refresh(name), name=f"refresh-{name}")
        await asyncio.sleep(0.01)  # the service does its work here
    print(failures)


asyncio.run(main())
```

| Argument | Meaning |
|---|---|
| `limit` | how many tasks may run at a time; default 1000 |
| `on_error` | called with the task and its error; default: this module's logger |
| `grace` | seconds a cleanup may take on closing, before a second cancellation; default 5 |

## Benchmark

```bash
velopt bench concurrency.owned_tasks --quick
```

One job in ten fails and one in ten never ends. The same jobs finish both ways.
`errors_reported` and `left_behind` show what the owner adds.

## Time complexity

O(1) for each task, O(running tasks) to close.

## Space complexity

O(running tasks), at most `limit`.

## Trade-offs

- A set entry and a callback for each task: a small price next to the task itself, and no gain in
  speed.
- If you await all of the tasks and want the first failure to end the rest, use
  `asyncio.TaskGroup`.

## Limitations

- Closing cancels. If the jobs must finish, wait for them before you close.
- A task that ignores two cancellations cannot be ended. `aclose` then raises `TasksStuck`, which
  names the tasks and holds them in `tasks`.
- `OwnerClosed` and `TooManyTasks` close the coroutine they refuse.
- If you await a returned task yourself, its error reaches you and `on_error`.
- An `on_error` that raises is reported by the event loop; the other tasks are not affected.
- For one event loop. It is not thread-safe.

## Tests

`tests/concurrency/owned_tasks` covers collection of unreferenced tasks, one report per failure,
the limit, closing with endless, stubborn and failing tasks, closing twice, and cancellation while
closing.
