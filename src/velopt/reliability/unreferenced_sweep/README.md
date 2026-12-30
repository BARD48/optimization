# Unreferenced sweep

`reliability.unreferenced_sweep`

## Problem

Previews, exports and other outputs are written to a store, and a record names the current one.
When an output is replaced or its document deleted, the old object stays, and the store grows for
ever. Deleting whatever no record names seems easy, but a job writes its object first and its
record afterwards: in between, a good object looks like garbage.

## When to use it

- Objects and the records that name them live in different systems without a common transaction.
- Outputs are replaced under new names, or their owners disappear.
- The objects of one kind share a prefix (a folder) of their own.

## Approach

Compare the store with the records, but believe neither too quickly: leave young objects alone,
look first and delete later, ask again right before each deletion, and stop if the records make no
sense.

## Baseline implementation

[baseline.py](baseline.py) deletes every listed object that the records do not name.

## Optimized implementation

[optimized.py](optimized.py):

1. Reads all names from the records. If that fails, or none of them lies under the prefix, it
   raises `RecordsUnusable`: an empty answer is a sign of a wrong query or an empty database, not
   of a store full of garbage.
2. Lists the store page by page and notes unnamed objects older than `grace`, at most `limit`.
3. With `dry_run=True`, which is the default, that is all.
4. Otherwise it asks again for each object: if a record names it now, or it has been written anew
   since, it is spared. If not, it is deleted. An error with one object does not stop the others.

## Usage

```python
from velopt.reliability import StoredObject, sweep_unreferenced


class DictStore:
    def __init__(self, objects):
        self.objects = objects  # name -> (size, time of the last write)

    def page(self, prefix, token):
        names = [name for name in self.objects if name.startswith(prefix)]
        return [StoredObject(name, *self.objects[name]) for name in names], None

    def modified(self, name):
        return self.objects[name][1] if name in self.objects else None

    def delete(self, name):
        self.objects.pop(name, None)


store = DictStore({"previews/1.png": (900, 0.0), "previews/2.png": (950, 0.0)})
records = {"previews/2.png"}
report = sweep_unreferenced(
    store,
    lambda: records,
    lambda name: name in records,
    prefix="previews/",
    grace=86_400,
)
print([found.name for found in report.found], report.deleted)  # found, not deleted: a dry run
```

| Argument | Meaning |
|---|---|
| `names_in_records` | returns every name the records hold |
| `is_named` | asks the records for one name, right before its deletion |
| `prefix` | only names below it are looked at; ends with `/` |
| `grace` | seconds; longer than the longest job from writing its object to its record |
| `limit` | most objects found in one run; `report.more` says that there are others |
| `dry_run` | `True` unless you say otherwise |

## Benchmark

```bash
velopt bench reliability.unreferenced_sweep --quick
```

A store in memory holds replaced versions and outputs of running jobs. Both ways must remove the
same garbage. `lost_objects` counts objects that a record names in the end and that were deleted.

## Time complexity

O(n) for n objects under the prefix, in pages, and two short questions for each deletion.

## Space complexity

O(r + `limit`) for r names in the records under the prefix. The store's list is not kept.

## Trade-offs

- It is slower than deleting at once, because of the second look. It is meant for a quiet job at
  night, not for a request.
- Garbage stays for the grace period.
- When a record is replaced by your own code, delete the old object right after the commit. The
  sweep is then only for what a crash has left over.
- If the store can expire objects by itself and every object has a known end, use that.

## Limitations

- **`grace` must exceed the longest job**, including its retries. The second look closes the gap
  for records written during the sweep, not for a job that is still running.
- Between the second look and the deletion a tiny gap remains. A job that brings an old object
  back to life must write it anew.
- Names in the records must be spelled as in the store. The check for the prefix catches a list in
  which all are spelled otherwise, not one in which some are.
- `RecordsUnusable` and errors while listing are raised before anything is deleted. `ValueError`
  for a prefix without `/` at its end, a grace that is not above 0 or a limit below 1.
- The clock must agree with the store's time stamps. Objects from the future count as young.
- Synchronous. Two sweeps at the same time do no harm, but run one.

## Tests

`tests/reliability/unreferenced_sweep` covers random stores, the exact end of the grace period,
unusable records, foreign prefixes, pages, the limit, changes between the two looks, and errors of
single objects.
