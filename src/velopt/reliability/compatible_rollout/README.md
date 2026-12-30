# Version check before the work

`reliability.compatible_rollout`

## Problem

Code and data are not updated in the same moment. New code reaches a partition whose migration has
not run yet, does the first half of a request, and fails at the statement that needs the new column.
Refusing to start until everything is migrated is no better: one slow partition stops all others.

## When to use it

- The data is divided into partitions that are migrated one after the other: a schema per tenant,
  shards, index versions, file formats.
- New code may run before all of them are done.

## Approach

Read the version of a partition before the first statement and compare it with what the code needs.
Remember "new enough" for good, and "too old" only for a few seconds. Treat "no answer" as what it
is, and remember it not at all.

## Baseline implementation

[baseline.py](baseline.py) runs the statements of a request in order. The one that does not fit
raises, after the earlier ones have done their work.

## Optimized implementation

[optimized.py](optimized.py): `SchemaGate.check(partition)` returns or raises.

- `SchemaTooOld` names the version found and the one needed. The store is asked again after
  `recheck` seconds, so the partition opens by itself when its migration is done.
- `SchemaUnknown` has the original error as its cause. The next request asks again.
- Each partition has a lock of its own. Many first requests at once cause one read, and a partition
  that answers slowly delays nobody else.
- A partition that has passed costs one look into a set.

## Usage

```python
from velopt.reliability import SchemaGate, SchemaTooOld

versions = {"north": 7, "south": 6}  # really: SELECT max(version) FROM <partition>.migrations
gate = SchemaGate(versions.__getitem__, needs=7)

for partition in ("north", "south"):
    try:
        gate.check(partition)
        print(partition, "ready")
    except SchemaTooOld as error:
        print("answer 503 with Retry-After:", error)
```

Run the example with `velopt demo reliability.compatible_rollout`.

## Benchmark

```bash
velopt bench reliability.compatible_rollout --quick
```

Requests arrive for many partitions; some of these are migrated only later. The same partitions must
be served in the end. Reported are requests that stopped halfway and how often a version was read.

## Time complexity

O(1) for each request. One read for each partition that is ready, and one per `recheck` seconds for
each that is not.

## Space complexity

O(number of partitions seen).

## Trade-offs

- A migrated partition is refused for up to `recheck` seconds more. A smaller value finds out
  sooner and asks more often.
- The first request of each partition is slower by one read. Call `check` at start for the
  partitions that matter.
- The gate moves the failure to a better place. It does not make old data usable: where code can
  work with both versions, that is still the smoother rollout.

## Limitations

- Versions must only grow. After a restore from a backup, call `forget`, in every process.
- One direction only: old code on newer data is not noticed. Migrations have to stay readable for
  the old code until it is gone, or old code needs a check of its own for a highest version.
- The migration has to write its version last, after its changes, best in the same transaction.
- The names of partitions are kept. Check that a partition exists before asking the gate, if the
  name comes from outside.
- `check` waits for the store. From async code, call it in a thread, or read the version first.

## Tests

`tests/reliability/compatible_rollout` checks that nothing is done on an old partition, that one
partition cannot hold up another, when the store is asked again and when not, errors of the store,
and many threads at once.
