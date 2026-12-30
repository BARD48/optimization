# Usable first

`reliability.usable_first`

## Problem

An item passes through one long pipeline: read, check, summarise, translate, draw a preview. Until
the last step is done nobody can use it, although it was useful after the second one. If a late step
fails, the item does not appear at all.

## When to use it

- An item has a few essential steps and some slow or unreliable ones that only add to it.
- Readers can work with an item that says what it still lacks.

This is about stored items whose enrichments are jobs of their own. Take `respond_then_refine` for a
single answer whose extras may be lost when the process ends.

## Approach

Split the steps in two groups. The essential ones publish the item in one transaction, together
with the names of the enrichments that are to follow. Each enrichment then runs as a job of its own
and adds its result under its own name.

## Baseline implementation

[baseline.py](baseline.py) runs all steps and then stores the item. A failing enrichment keeps the
item from being stored.

## Optimized implementation

[optimized.py](optimized.py) keeps items and outstanding enrichments in two SQLite tables:

1. `publish` stores the value and the list of enrichments. Every publication gets a new version
   number that is never used again, not even after `remove`.
2. `run_stages` takes the oldest waiting enrichment, counts the attempt on the disk, calls the
   function and attaches the result.
3. `attach` changes a row only if it still belongs to the version the work was made from. A result
   for a replaced item changes nothing and is reported as stale.
4. An exception is noted at the item. After `max_attempts` the enrichment is given up and listed in
   `failed`. The value and the other extras stay as they are.
5. `get` reads value, extras and marks in one transaction, so a reader never sees half a change.

## Usage

```python
from velopt.reliability import StagedItems, run_stages

with StagedItems() as items:  # or StagedItems("items.db")
    items.publish("doc-1", {"text": "to be or not to be"}, ["words", "language"])
    print(items.get("doc-1").value)  # usable now

    def words(item):
        return len(item.value["text"].split())

    report = run_stages(items, {"words": words})  # another worker looks after "language"
    item = items.get("doc-1")
    print(report.added, item.extras, item.waiting, item.complete)
```

Run the example with `velopt demo reliability.usable_first`.

## Benchmark

```bash
velopt bench reliability.usable_first --quick
```

Both variants do the same steps for the same documents, and the finished items are compared. The
figure to look at is `mean_steps_until_readable`: how many steps were done before an item could be
read, on average.

## Time complexity

The steps cost the same. Each enrichment adds two short transactions, O(log n) for n outstanding
enrichments.

## Space complexity

One row per item and one per enrichment, on the disk or in memory.

## Trade-offs

- The total work does not shrink; it becomes a little more. What improves is when an item is useful.
- Every reader has to deal with items that lack something. If nobody can use an unfinished item,
  keep the single pipeline, or make it resumable with `reliability.resumable_steps`.
- Enrichments that take less time than a write to the disk do not deserve a stage of their own.

## Limitations

- An enrichment can run more than once: after a crash, or when two workers run at the same time.
  Its result is stored once per version, but effects elsewhere must be repeatable.
- To share the work between many workers without computing anything twice, hand out the enrichments
  with a lending queue such as `reliability.leased_jobs` and use only `publish` and `attach` here.
- `run_stages` tries each waiting enrichment once per call. When to call it again is up to you.
- Values and results are JSON. A value that JSON cannot hold raises `TypeError` in `publish`; a
  result counts as a failed attempt.
- `KeyboardInterrupt` and the like end `run_stages`; the attempt stays counted.
- A `StagedItems` can be shared by threads. Calls block for the length of a disk write, so use
  `asyncio.to_thread` in a coroutine.

## Tests

`tests/reliability/usable_first` reads an item at every stage, lets enrichments fail, be replaced,
be removed and be interrupted, kills a process in the middle, and runs two workers at once.
