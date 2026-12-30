# Replace a helper despite a close error

`reliability.replace_despite_close_error`

## Problem

A helper (connection, client, renderer, child process) is renewed now and then. Closing the old
one raises or hangs, usually because it is already dead, so the new one is never opened. Every
later job fails until somebody restarts the service.

## When to use it

- One long-lived helper object with `open` and `close`, replaced by age, use count or breakage.

To run functions in a child process of their own, `concurrency.warm_child` has this built in; to
restart background loops, use `reliability.supervised_loops`.

## Approach

Detach the old helper before doing anything with it. Close it as well as possible under a time
limit, record a failure, and open the new one in any case.

## Baseline implementation

[baseline.py](baseline.py), `CloseThenOpen`.

## Optimized implementation

[optimized.py](optimized.py), `RenewingHelper`: `close` runs in a thread of its own; if it does
not return in time, `kill` is called and the replacement goes on. A failed `open` is tried again
after a pause. Errors for which `broken` is true mark the helper for replacement and reach the
caller, who decides whether to repeat the job.

## Usage

```python
from velopt.reliability import RenewingHelper


class Session:
    def close(self):
        raise OSError("already closed by the server")


with RenewingHelper(Session, Session.close, max_uses=1) as session:
    print(session.call(lambda s: "first"), session.call(lambda s: "second"), session.opened)
```

Run the example with `velopt demo reliability.replace_despite_close_error`.

## Benchmark

```bash
velopt bench reliability.replace_despite_close_error --quick
```

Jobs on a helper that is renewed every five uses; every third one cannot be closed. Look at
`jobs_answered`.

## Time complexity

O(1) per call; a renewal costs one thread start besides `close` and `open`.

## Space complexity

O(1); at most one live helper and one that is being closed.

## Trade-offs

- A thread per renewal: pointless for a helper whose `close` cannot fail.
- Jobs run one after another. For parallel jobs, keep one `RenewingHelper` per worker.

## Limitations

- A thread cannot be stopped. A `close` that hangs for ever keeps its thread and helper; further
  old helpers are then only killed, or, without `kill`, dropped and recorded as `abandoned`.
- `open` has no time limit of its own.
- `ValueError` for limits that make no sense, `HelperUnavailable` when there is no helper,
  `RuntimeError` after `close`. Thread-safe.

## Tests

`tests/reliability/replace_despite_close_error` uses events and an injected clock: failing and
hanging closes, kill, broken helpers, failing opens with the pause, ages and use counts, and that
no thread is left.
