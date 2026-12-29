# Mark every request and follow the mark

`measurement.marked_requests`

## Problem

A drill kills a server, moves a database or lets clients retry. Afterwards the number of records
matches the number of requests, and yet one request ran twice and another never. Totals cannot tell.

## When to use it

- A crash, failover or restart drill under load, where effects must happen exactly as often as told.
- Testing retries, queues with redelivery, or a new idempotency key.

## Approach

Put a unique random mark into every request. Let the stand-in for the downstream service log the mark
and kind of each call, and search the stored records for the same marks. Report for every mark how
often it was seen, beside what its client was told.

## Baseline implementation

[baseline.py](baseline.py) compares the totals of accepted requests, calls and records.

## Optimized implementation

[optimized.py](optimized.py):

1. `mark()` gives a new mark; all retries of a request carry the same one.
2. `told` records the final answer: `accepted`, `refused` or `unknown` (no answer).
3. `downstream(payload, kind)` searches each call for marks; a batch counts for each of them.
4. `stored(records)` searches the records that are found afterwards.
5. `report(calls=..., rows=...)` states what a done request does. It returns the distribution for each
   kind and every request that deviates, with one or more names:

| Told | Effect | Name |
|---|---|---|
| accepted | less than expected | `lost` |
| any | more than expected | `doubled` |
| refused | any | `done although refused` |
| unknown | any | `unknown and done` |

A kind of call that was not declared is an `unexpected call`. Marks that nobody sent are `strangers`.

## Choosing the place of the mark

The mark must travel to the downstream service and into the records, and must not change what the
system does with the request. A mark inside the text that a cache or a deduplication keys on makes
every request new: the drill then never takes the cached path, and nothing fails to tell you. Use a
field that is passed on and stored but is no part of such a key, such as a note, a tag or a user
label. Test it with `mark_changes_key`, and compare the number of downstream calls for a repeated
request with and without marks.

## Usage

```python
from velopt.measurement import MarkedRun

run = MarkedRun()
records = []


def serve(request):
    run.downstream(request, "model")
    records.append({"note": request["note"]})


mark = run.mark()
serve({"text": "hello", "note": mark})
serve({"text": "hello", "note": mark})  # a retry that was not recognised
run.told(mark, "accepted")
run.stored(records)
report = run.report(calls={"model": 1})
print(report.distribution, report.marks("doubled") == (mark,))
```

In an HTTP drill call `run.downstream(body, kind)` in the handler of a
[stand_in_service](../stand_in_service/README.md) and pass the dumped rows to `stored`.

## Benchmark

```bash
velopt bench measurement.marked_requests --quick
```

A small service runs one request in ten twice and loses one in ten, so that the totals agree.
`requests_found_wrong` counts the requests that the report names.

## Time complexity

O(size of the payload) for each call and record; O(requests × kinds) for the report.

## Space complexity

O(requests): one entry for each mark and kind.

## Trade-offs

- It needs a stand-in or a log at the downstream side, and a way to read the records.
- A count of work done tells whether a run did its work at all; see
  [effect_counters](../effect_counters/README.md). To make a repeated request have one effect, see
  [idempotent_effects](../../reliability/idempotent_effects/README.md).

## Limitations

- A mark that is encoded, compressed, truncated or rewritten on the way is not found. `unmarked` in
  the report counts calls and records without any.
- Records are searched one by one: a request whose row is split over two tables counts twice unless
  you search one table, or state `rows` accordingly.
- Judge effects when the system has come to rest. Work still in a queue looks lost.
- Call `stored` once for each record. It cannot tell a second search from a second record.
- Kinds that happen only on some paths, such as a call that a cache saves, need their own drill.
- `ValueError` for an unknown mark, two different answers, or a report that expects nothing.

## Tests

`tests/measurement/marked_requests` drills the service with each fault and without, checks each
named combination, batches, strangers, unmarked calls, encoded payloads, threads and the test for the
place of the mark.
