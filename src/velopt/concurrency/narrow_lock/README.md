# Compute outside the lock

`concurrency.narrow_lock`

## Problem

A shared table is protected by one lock, and a missing value is computed while the lock is held.
One slow computation then stops everybody: those who need another key, and even those whose value
is already in the table.

## When to use it

- Threads share computed values, and computing one takes much longer than looking it up.
- Different keys are asked for at the same time.
- Computing a value twice now and then is harmless: no side effects, and the cost is bearable.

## Approach

Only the table needs the lock, and only for two short moments. Look first; if the value is missing,
let go of the lock, compute, take the lock again, and look *again* before storing: another caller
may have been faster. The first published value wins, so all callers share one object.

## Baseline implementation

[baseline.py](baseline.py) computes inside the lock. It never computes a key twice, and it never
does two things at once.

## Optimized implementation

[optimized.py](optimized.py):

1. Under the lock: return the value if it is there, else remember how many discards there were.
2. Without the lock: `compute(key)`.
3. Under the lock: if another caller has published the key, take that value and drop the own one.
   If a discard came in between, hand the value out but do not store it, because it may be based on
   what the discard was meant to get rid of. Otherwise store it.

## Usage

```python
from velopt.concurrency import KeyedStore

store = KeyedStore()
assert store.get("report", len) == 6  # computed
assert store.get("report", len) == 6  # from the table
store.discard("report")
print(f"{store.dropped} values were computed in vain")
```

`compute` receives the key. `dropped` counts the double work. Run the example with
`velopt demo concurrency.narrow_lock`.

## Benchmark

```bash
velopt bench concurrency.narrow_lock --quick
```

Eight threads ask for keys, some of them popular; a missing value takes a short wait that stands
for a file or a query. All answers are compared. `computed` shows the double work, `most_computing`
how many computations ran side by side.

## Time complexity

O(1) and two short lock periods for a miss, one for a hit, apart from `compute`. A caller waits for
other callers' table access, never for their work.

## Space complexity

O(keys stored), plus one value under way for each computing caller.

## Trade-offs

- **When computing twice is not acceptable, do not use this.** That is the case when `compute`
  writes, sends or charges something, when it is so heavy that a second run hurts, or when many
  callers miss the same key together after a restart. Then use a lock for each key (`KeyedLock` in
  this package): it also keeps other keys moving, and the second caller waits instead of working.
- If `compute` is as quick as the lookup, the single lock is simpler and not slower.
- Pure Python computations still share the interpreter lock: other callers are no longer blocked,
  but the computations themselves do not get faster together.

## Limitations

- The double work for one key is limited by the number of callers that miss at the same time. Once
  a value is stored, it is not computed again.
- `discard` of any key keeps all computations that run at that moment from being stored. That costs
  a repeated computation, never a wrong value.
- The store has no size limit and drops nothing by itself.
- Thread-safe. Not for coroutines: `compute` is a plain function. An error of `compute` is raised to
  its caller and not stored.

## Tests

`tests/concurrency/narrow_lock` measures with a fake clock how long the lock is held, proves that
others are served during a computation, that callers that miss together get one object, that double
work is counted and limited under random load, and covers errors, `None`, nested use and discards.
