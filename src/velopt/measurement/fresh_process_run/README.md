# Each run in a fresh process

`measurement.fresh_process_run`

## Problem

Two runs in the same process are not alike. The second one finds loaded modules, filled caches and a
heap that has grown already, and the peak memory of the process still belongs to the larger of the
two. The order of the runs decides what is measured.

## When to use it

- Peak memory of single runs is compared, on any system.
- The cost of the first call matters: imports, cold caches, the first connection.
- A run may crash or hang, and the measurement must go on.

## Approach

Start a new interpreter for each run, call the function there, and send back its result, its time
and the peak of that process.

## Baseline implementation

[baseline.py](baseline.py) calls the function in the present process and reads the peak of that.

## Optimized implementation

[optimized.py](optimized.py):

1. The function is sent by name, so it must be importable. A lambda, an inner function or one of the
   running script is refused before a process is started, with the reason.
2. The call goes to the child in a file, and its answer comes back in one, so a large result or a
   talkative function cannot block a pipe.
3. The child times only the call. It reads its peak before and after, so that the interpreter's own
   share is known.
4. An exception comes back with the child's traceback. A process that ends without an answer is
   reported with its exit code and the end of its output.
5. On a timeout, or when the caller is interrupted, the child is ended with what it started. The child
   also watches a pipe: if this process dies, the pipe closes and the child ends itself.

## Usage

```python
from velopt.measurement import FreshRunFailed, run_fresh

run = run_fresh(sorted, ([3, 1, 2],), {"reverse": True}, timeout=30)
assert run.value == [3, 2, 1]
print(run.seconds, run.cpu_seconds, run.peak_rss, run.peak_before)

try:
    run_fresh(int, ("many",))
except FreshRunFailed as failure:
    print(failure.error, failure.details)
```

Your own functions work the same way when they live in a module: not in the script you start, and
not in a notebook.

## Benchmark

```bash
velopt bench measurement.fresh_process_run --quick
```

A large job runs first and a small one second. `last_job_mib` is how much the small one seems to
need. The time shows what a new process costs.

## Time complexity

The function, plus the start of an interpreter and the import of the function's module.

## Space complexity

A second interpreter. Arguments and result exist twice for a moment, and once in a temporary file.

## Trade-offs

- **Starting a process is far slower than a short function.** Repeat a short function inside one
  fresh run instead of starting a process for each call.
- Everything is cold, which is not how a long-lived service behaves. Measure warm code in one process,
  with an order that treats all variants alike ([mirrored_order](../mirrored_order/README.md),
  [balanced_order](../balanced_order/README.md)).
- If jobs run one at a time in the same process on Linux, [job_peak](../job_peak/README.md) gives their
  peaks without a new process.

## Limitations

- `ValueError` for a function that cannot be imported by name, for arguments that cannot be pickled
  and for a `timeout` that is not above 0.
- `FreshRunFailed` (a `RuntimeError`) if the function raises, if its result cannot be pickled, or if
  the process ends without an answer. `FreshRunTimeout` is also a `TimeoutError`; `timeout` includes
  the start.
- The child gets this process's environment, working directory and import path, but no global state:
  settings changed at run time are not there.
- The caches of the operating system stay warm: files that were read are read from memory again.
- Processes that the function starts and leaves behind after it has returned are not ended. After a
  timeout they are, unless they have left their group (POSIX) or their parent has ended (Windows).
- For untrusted programs, or for limits on memory, use a sandbox;
  [limited_child](../../reliability/limited_child/README.md) sets limits.
- Safe for threads. In asyncio call it with `asyncio.to_thread`; a cancelled task does not end the
  child before its timeout.

## Tests

`tests/measurement/fresh_process_run` covers results, both kinds of peaks, every refusal, errors,
results that cannot be sent, silent exits, long output, timeouts, and that neither a timeout nor
the death of the calling process leaves a process behind.
