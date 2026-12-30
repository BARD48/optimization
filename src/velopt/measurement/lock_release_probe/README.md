# Lock release probe

`measurement.lock_release_probe`

## Problem

Will a pool of threads make this faster? For Python code the answer is no, because only one thread
runs at a time. For native code it depends: a function may give up the interpreter's lock while it
works, or it may not. Sorting and summing are written in C and keep it. People assume, and then
wonder about threads that bring nothing.

## When to use it

- Before you put calls of a library into a thread pool.
- After an update of a library, or for one without documentation about its threads.
- To check that your own native extension really gives up the lock.

## Approach

Try it. A second thread counts as fast as it can, alone and while the call runs. If the call keeps
the lock, the counter hardly moves.

## Baseline implementation

[baseline.py](baseline.py) guesses from the language in which the function is written.

## Optimized implementation

[optimized.py](optimized.py):

1. Starts a thread that counts in small steps and offers the lock after each one.
2. Measures its speed alone, during the call, alone, during the call, and so on. Each speed during
   the call is divided by the faster of its two neighbours.
3. Judges the median share. A call that keeps the lock leaves the counter far below a fiftieth of
   its speed; one that gives it up stays far above a tenth.
4. Between the two it goes on for up to three times as many rounds, and then answers `None`.
5. On an interpreter without a global lock the answer is yes, without a trial.

## Usage

```python
import hashlib

from velopt.measurement import releases_lock

block = bytes(4 << 20)
numbers = list(range(100_000))
for name, call in {
    "sha256": lambda: hashlib.sha256(block),
    "sum": lambda: sum(numbers),
}.items():
    found = releases_lock(call, rounds=5)
    print(name, found.releases, "-", found.reason)
```

## Benchmark

```bash
velopt bench measurement.lock_release_probe --quick
```

Calls with a known behaviour. Both variants must agree about a large hash and a Python loop, where
the language tells the truth. `wrong_answers` counts mistakes and open answers over all of them.

## Time complexity

About 2 × `rounds` stretches of `seconds`, or of one call if that takes longer. Up to three times as
much when the answer is not clear.

## Space complexity

O(rounds), and one thread for the time of the trial.

## Trade-offs

- It takes a moment and one processor. Use it while deciding, not in a running service.
- If the documentation says it, believe the documentation.
- `releases=True` is necessary for a gain from threads, not sufficient. Memory bandwidth, locks of
  the library or small inputs can still prevent it: measure the pool itself.

## Limitations

- The answer holds for this input. Many functions give up the lock only above some size.
- Calls of a few microseconds may look as if they kept the lock, since the other thread needs time
  to wake up. Choose inputs that take some milliseconds.
- `share` is a rough figure, more so while other programs use the processors.
- With one processor the answer is `None`.
- The call runs many times and must be repeatable. Its exceptions pass through, and the counting
  thread is ended.
- Do not run two trials at once: their counters disturb each other.
- `ValueError` for fewer than three rounds or a length that is not positive.

## Tests

`tests/measurement/lock_release_probe` tries native calls that give up the lock and ones that keep
it, Python code, the limits of the decision with made-up shares, interpreters without a lock and
machines with one processor, and checks that no thread is left.
