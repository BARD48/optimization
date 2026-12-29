# Warm child process

`concurrency.warm_child`

## Problem

Some work belongs in a process of its own: a parser that crashes on bad files, a library that
leaks, a call that can hang. Starting Python and importing the library for every small job often
costs more than the job.

## When to use it

- Jobs are short and many, and the function needs imports or set-up that stay useful.
- A crash, a leak or a hang must not reach the rest of the program.
- Input and output are JSON values and bytes.

## Approach

Keep one child and give it one job after another. Replace it when there is a reason: after a
number of jobs, when it holds too much memory, when it is not used, when it hangs or when it has
crashed.

## Baseline implementation

[baseline.py](baseline.py) starts a new interpreter for each job.

## Optimized implementation

[optimized.py](optimized.py):

1. The child runs the same file as a script and imports your function once.
2. A message is two lengths, a JSON value and raw bytes. There is no pickle: a child that was
   taken over by a bad input cannot make the parent run code. What the function prints goes to
   stderr and cannot disturb the messages.
3. A small thread in the parent watches the time. If a job takes too long it kills the child, and
   the waiting caller sees the end of the pipe. If no job comes for `idle` seconds it ends the
   child.
4. After a job the child reports how much memory it holds. Above `max_memory`, or after
   `max_jobs`, the next job gets a new child.
5. Whatever ends a child, its pipes are closed and it is waited for, so no zombie is left. When
   the parent dies, the pipe closes and the child ends by itself.

## Usage

```python
from velopt.concurrency import WarmWorker, WorkerError

# A function in an importable module: def word_counts(value, data): return value, data
FUNCTION = "velopt.concurrency.warm_child.jobs:word_counts"

if __name__ == "__main__":
    with WarmWorker(FUNCTION, timeout=30, max_jobs=500, max_memory=512 * 2**20) as worker:
        for text in (b"to be or not to be", b"one two two"):
            try:
                value, data = worker.call({"top": 2}, text)
                print(value, data)
            except WorkerError as error:
                print("this job has no result:", error)
```

From asyncio: `await asyncio.to_thread(worker.call, value, data)`.

| Argument | Meaning |
|---|---|
| `function` | `"package.module:name"`, called in the child with a JSON value and bytes |
| `timeout` | seconds for a job, including the start of a child; default 30, also for each `call` |
| `idle` | seconds without a job after which the child ends; default 60 |
| `max_jobs` | jobs for one child; default 1000 |
| `max_memory` | bytes a child may hold after a job; default: no limit |

## Benchmark

```bash
velopt bench concurrency.warm_child --quick
```

The same few jobs, in a new process each and in one warm child. Starting and ending the child is
part of its time, so the difference grows with the number of jobs.

## Time complexity

O(size of the message) for each job, plus one process start for each child.

## Space complexity

One idle child and one thread. A message is held once on each side.

## Trade-offs

- For a single job it is no faster than a new process.
- A child reports ready after it has imported the function's module. Import there only what every
  job needs and the rest inside the function: a new child then loads no more than its first job
  asks for before it starts it. A later job pays for the first use of another import.
- A child that is kept carries its state from job to job: a module that was changed by one job is
  changed for the next. Use `max_jobs=1` where each job needs a clean process.
- Copying large data through a pipe takes time. Pass a file name when a file exists anyway.
- For heavy jobs that should run side by side, `concurrent.futures.ProcessPoolExecutor` fits
  better. It uses pickle and gives up the whole pool after a crash.

## Limitations

- `JobFailed` carries the type and text of the error, not the exception itself.
- `WorkerCrashed` and `WorkerTimeout` do not repeat the job, because it may have had effects.
- The function must be importable by name. A function of the main script or a lambda is not.
- A process that the function starts is not ended with the child.
- `max_memory` is looked at after each job and does not stop a job that grows. It is the memory in
  use on Linux, the committed memory on Windows, and the peak on macOS.
- One job at a time. Safe for threads, which wait for their turn; the wait is not part of
  `timeout`.
- Not for a program frozen into a single executable: the child needs this file and a Python
  interpreter.

## Tests

`tests/concurrency/warm_child` runs real child processes: reuse, large and binary data, printing
functions, errors, crashes, hangs, replacement by count and by memory, the idle end, a child that
dies between jobs, calls from several threads, and that no process or thread is left.
