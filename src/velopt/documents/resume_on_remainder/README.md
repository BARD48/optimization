# Resume on the remainder

`documents.resume_on_remainder`

## Problem

One long run goes over many pages, rows or messages. Somewhere it goes wrong: the output starts to
repeat itself, breaks off, or an error comes. The usual answer is to run everything again. All the
good work before that place is done a second time, and the next run may go wrong somewhere else.

## When to use it

- One run handles many units and gives one result for each, in order.
- It can be told for each result whether it is sound and belongs to its unit.
- A run is expensive, and runs do go wrong.

## Approach

Check the results from the front. Keep them up to the first wrong one, and let the next run begin
there. If a run gives nothing at all, try fewer units at once. A unit that fails even alone is
reported, and the run goes on behind it.

## Baseline implementation

[baseline.py](baseline.py) runs everything again until every result of one run is sound.

## Optimized implementation

[optimized.py](optimized.py):

1. The first run gets all units. The sound results at its beginning are kept, with their indexes.
2. The next run gets the units behind them, and so on.
3. A run without a sound result at its beginning is repeated with half of the units. After a success
   with a whole smaller region, the next region is twice as large.
4. A unit that fails alone is given up after at least two runs that began with it. The next region
   is as large as before the halving, so one bad unit does not make all later runs small.
5. The number of runs is limited. What is left then is returned as `rest`.

`process` may be a generator. It is closed at the first wrong result, which saves the remainder of a
run that has lost its way.

## Usage

```python
from velopt.documents import process_with_remainder

pages = ["one", "two", "", "four", "five"]
regions = []


def read(region):
    regions.append(list(region))
    return [page.upper() for page in region[:2]]  # breaks off after two pages


def belongs(page, result):
    return bool(result) and result == page.upper()


result = process_with_remainder(pages, read, belongs)
assert result.done == {0: "ONE", 1: "TWO", 3: "FOUR", 4: "FIVE"}
assert result.failed == {2: None} and not result.rest
assert regions[1] == ["", "four", "five"]  # the first two are not read again
assert not result.complete
```

| Result | Meaning |
|---|---|
| `done` | the sound results by index, in order |
| `failed` | the index of each unit that fails alone, with its error or `None` |
| `rest` | the indexes that were not reached within `max_runs` |
| `runs`, `units_sent` | how much work it was |
| `error` | the last error of `process`, also if the unit worked later |

## Benchmark

```bash
velopt bench documents.resume_on_remainder --quick
```

A simulated converter loses its place at a random page and repeats itself from there on. Both ways
must end with the same results for all pages. `pages_processed` shows the difference in work.

## Time complexity

O(n) processed units if runs go wrong seldom. For each bad unit, up to about log n runs are added,
which together process O(n) units. `check` is called once for each result up to the first wrong one.

## Space complexity

O(n) for the results.

## Trade-offs

- The units may also be regions of one image whose reading breaks off: crop from where the output
  broke, map the positions back to the whole image, halve the region when a pass yields nothing
  sound, and keep a block that was read twice only once.
- It needs a check that notices a wrong result. A weak check keeps wrong results for good, while a
  complete new run might have replaced them by chance.
- Every run costs its start: loading, a prompt, a connection. With short inputs and a costly start,
  running everything again may be as good.
- If most units fail alone, the runs get small and many. Then process unit by unit from the start.
- If it is known at what length runs go wrong, use regions below this length from the start.

## Limitations

- Units must not depend on earlier ones. If a result needs the page before, `process` has to look it
  up itself.
- Results are matched by position. More results than units are ignored; a result that was left out
  in the middle shifts the others, which the check must notice.
- Every `Exception` of `process` counts as a run without further results. For an error that has
  nothing to do with the units, such as a lost connection, repeat inside `process`; otherwise runs
  are used up. `KeyboardInterrupt` and its like pass through.
- An exception of `check` passes through, and the results so far are lost.
- `process` sees some units again. It must not matter if a unit is processed twice.
- `ValueError` for `max_runs` below 1. No state is kept, so threads may call it at the same time.

## Tests

`tests/documents/resume_on_remainder` runs random faults of several kinds: results that repeat,
break off, are left out, or come with an error, and units that always fail. Each time the parts must
join to the whole without a gap or an overlap, only sound results may be kept, and no unit may be
sent again once it is done. It also covers the limit on runs, generators and errors of the check.
