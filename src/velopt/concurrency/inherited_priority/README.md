# Inherited priority

`concurrency.inherited_priority`

## Problem

Work is often done on behalf of other work: a helper call for a bulk job, a follow-up for an
urgent request. If each call names its own class, the ones that forget it fall into the default
class. Helper calls of bulk jobs then compete with urgent work, and follow-ups of urgent work wait
behind bulk.

## When to use it

- Work is served by class, and one job causes further calls or queued jobs.
- Several layers of code sit between the request and the call that has to be classed.

`two_lanes` separates heavy jobs from light ones and `shared_deadline` passes a time limit down;
this passes the class of the work down.

## Approach

Keep the class in a context variable. A nested scope can only lower it. Queued jobs and other
processes get it as a short text.

## Baseline implementation

[baseline.py](baseline.py) gives a call the class it names, and the default otherwise.

## Optimized implementation

[optimized.py](optimized.py): `work_class` sets the class for a block, `current_class` reads it,
`pack_class` and `unpack_class` carry it through a queue or a process border, and `carry` binds a
function to it for a thread or a pool.

## Usage

```python
from velopt.concurrency import WorkClass, current_class, pack_class, unpack_class, work_class

with work_class(WorkClass.BULK):
    with work_class(WorkClass.URGENT):
        assert current_class() is WorkClass.BULK  # nested code cannot raise it
    job = {"class": pack_class()}
with work_class(unpack_class(job["class"])):
    assert current_class() is WorkClass.BULK
```

## Benchmark

```bash
velopt bench concurrency.inherited_priority --quick
```

A single worker serves a queue by class; jobs arrive one by one and make further calls. How long
urgent jobs and their follow-ups wait is reported, with each call naming its class (and forgetting
it) against inherited classes.

## Time complexity

O(1) per scope and per call.

## Space complexity

One context variable.

## Trade-offs

- A class is only a label. Something (a priority queue, lanes, reserved slots) has to act on it.
- A follow-up that really is more urgent than its cause needs `override=True`.
- Inherited low class can hold back work that others wait for; see `promote_awaited`.

## Limitations

- The packed text is not signed: a damaged or missing one gives `NORMAL`, and one from an
  untrusted source must not be believed.
- A new thread does not inherit the context; wrap the function in `carry`. Tasks and
  `asyncio.to_thread` copy it.
- Raises `ValueError` for a value that is no `WorkClass`.

## Tests

`tests/concurrency/inherited_priority` covers lowering and overriding, resetting after errors,
tasks, threads, a child process and damaged texts.
