# Limited child

`reliability.limited_child`

## Problem

A service parses files from outside, or runs a library that sometimes needs far too much. An input
that makes it loop, eat all memory or crash takes the whole service down, with every other request
in it.

## When to use it

- The input is not trusted, or the program is known to misbehave on some inputs.
- The job is long enough that starting a process does not matter, or safety matters more.

## Approach

Run the job as a program of its own, with a deadline, a memory limit, a cap on its output and an
environment that holds no secrets. End it together with everything it started. Report how it ended,
because a bad input, a lack of memory and a time-out call for different reactions.

## Baseline implementation

[baseline.py](baseline.py) calls the job inside the service.

## Optimized implementation

[optimized.py](optimized.py):

1. The child gets only a short list of variables such as `PATH`, plus the ones you pass.
2. **Linux:** the child leads a process group of its own. A shell sets the limit on its address
   space and then turns into the program. This avoids running Python code between fork and exec,
   which is not safe in a service with threads.
3. **Windows:** the child is created asleep, put into a job object with a memory limit, and woken up.
   The system ends the job when its handle is closed, so the child dies even if the service is
   killed.
4. Three threads feed the input, collect the output and keep the end of the error output. If the
   output exceeds the cap, the child is ended at once.
5. After the end or the deadline the whole group is killed, so nothing the child has started is left.
6. The outcome is one of `OK`, `FAILED`, `CRASHED`, `TIMED_OUT`, `OUT_OF_MEMORY` and
   `TOO_MUCH_OUTPUT`.

## Usage

```python
import sys
from velopt.reliability import ChildOutcome, run_limited

result = run_limited(
    [sys.executable, "-I", "-c", "import sys; print(len(sys.stdin.read()))"],
    stdin=b"untrusted text",
    seconds=10,
    memory=None if sys.platform == "darwin" else 512 * 1024 * 1024,
    max_output=100_000,
)
if result.outcome is ChildOutcome.OK:
    print(result.stdout.decode())
else:
    print(result.outcome, result.stderr[-200:])
```

`-I` keeps the interpreter from loading code out of the current directory. Run the example with
`velopt demo reliability.limited_child`.

## Benchmark

```bash
velopt bench reliability.limited_child --quick
```

Both variants compute the same summary of a table. The child is slower: it pays for the start of an
interpreter and for moving the data. What it buys is not a time, but `python peak` shows one part
of it, namely how much of the job's memory is inside the service.

## Time complexity

That of the job, plus the start of a process and O(n) for n bytes of input and output.

## Space complexity

In the service: the input, at most `max_output` bytes and the end of the error output.

## Trade-offs

- **It is always slower than a call.** For short jobs the start of the process outweighs everything
  else. Give one child many items, or keep such jobs inside if you trust them.
- A pool of long-lived workers avoids the start, but its workers keep what earlier jobs left behind,
  and a limit then holds for all jobs together.

## Limitations

- This contains accidents and simple attacks. It is not a sandbox: the child can read files, use the
  network and act with the rights of the service. For hostile code add a container, a separate user
  or a system call filter.
- **Memory on Linux** is the address space of each single process. Programs that reserve much more
  than they use (some runtimes and GPU libraries) need a generous limit. **On Windows** it is the
  memory committed by all processes of the child together. **On macOS** no such limit works;
  `NotImplementedError` is raised if one is asked for.
- On Windows the system reports a refused allocation. On Linux `OUT_OF_MEMORY` is recognised by what
  the child writes last on its error output, or by the kernel ending it. A child that ends silently
  counts as `FAILED`, and a hostile one can pretend. Do not base security decisions on it.
- On Linux a process that starts a session of its own leaves the group and is not killed, and a child
  goes on if the service itself is killed.
- `ValueError` for impossible limits, `OSError` if the program cannot be started. All else is an
  outcome. It is safe to call from many threads; each call uses three short-lived threads.

## Tests

`tests/reliability/limited_child` starts small programs that succeed, fail, crash, loop, hoard
memory, flood both outputs, ignore a large input, look for secrets and leave a grandchild behind.
All of them are limited in time and memory. It also checks interruption, start errors and that no
thread is left.
