# Out-of-memory victim

`reliability.oom_victim`

## Problem

A service hands heavy work to a child process. When memory runs out, the system stops one process,
and it does not know which of them can be replaced. If it picks the service, everything is down
because of a single job.

## When to use it

- Linux, above all in a container with a memory limit.
- Heavy work already runs in processes of its own and can be repeated.

## Approach

Linux keeps a mark for every process, `oom_score_adj`, that moves it forward or back in the line. A
process may raise its own mark without any right. Let the child raise it before it begins. If the
child is then stopped, the parent sees signal 9 and starts it again, a limited number of times.

## Baseline implementation

[baseline.py](baseline.py) starts the child like any other and passes its death on as an error.

## Optimized implementation

[optimized.py](optimized.py):

- `prefer_as_victim()` is for a worker process of your own, as its first call. It reads the mark,
  raises it if it is lower and reads it again. The answer is `False` where that is not possible.
- `spawn_expendable(command)` is for any program. A small shell raises its own mark and then turns
  into the program, so the mark is there from the first instruction and is inherited by everything
  the program starts. A function between fork and exec would do the same, but can hang in a service
  that has threads.
- `run_expendable(command)` runs the program to its end. Signal 9 is a loss and leads to another
  attempt, after a pause. Every other end is returned as it is.

No function ever lowers a mark or touches that of the service.

## Usage

```python
import sys
from velopt.reliability import ExpendableLost, run_expendable

command = [sys.executable, "-c", "import sys; print(len(sys.stdin.read()))"]
try:
    done = run_expendable(command, stdin=b"a large document", attempts=2, timeout=60)
    print(done.returncode, done.stdout.decode().strip())
except ExpendableLost as error:
    print("try again when there is more memory:", error)
```

In a worker process of your own, call `prefer_as_victim()` first. Run the example with
`velopt demo reliability.oom_victim`.

## Benchmark

```bash
velopt bench reliability.oom_victim --quick
```

Every second child is killed once. The kill is simulated by the child itself; no memory is used up.
Whatever the plain way finishes must be finished with the same result. `finished` out of `jobs` is
the figure to look at. `first_in_line` says whether this system knows the mark.

## Time complexity

The mark costs one start of a small shell, which then becomes the program. Each loss costs a new
run of the child from its beginning.

## Space complexity

Nothing beyond the child. `run_expendable` holds input and output in memory.

## Trade-offs

- It decides who is stopped, not whether. If the service itself grows until memory runs out, no
  child is large enough to help.
- Limits prevent more than this repairs: admit work by size (`reliability.memory_admission`) and
  give the child a limit of its own (`reliability.limited_child`).
- A job that needs more memory than there is fails in each attempt and disturbs the others each
  time. Keep `attempts` small.

## Limitations

- The mark exists on Linux only. Elsewhere everything runs, unmarked, and is reported as `False`.
- Memory use counts as well. A service that uses far more memory than the child can still be chosen
  if `score` is small; 1000 puts the child first practically always.
- A container setup that stops all processes of a group together ignores the mark.
- Signal 9 says that somebody killed the child, not who. An operator's `kill -9` looks the same.
- An ordinary process cannot lower a raised mark again. Do not call `prefer_as_victim` in the
  service, nor in a process that later does important work.
- `ValueError` for a score outside 1 to 1000. `OSError` if the program does not exist.
- The functions are safe in any thread and block; use `asyncio.to_thread` in a coroutine.

## Tests

`tests/reliability/oom_victim` never uses up memory. It raises marks in ordinary files, runs the
shell line where there is a shell, reads the real mark back on Linux, simulates kills, and checks
the bound on attempts, timeouts and errors of the program itself.
