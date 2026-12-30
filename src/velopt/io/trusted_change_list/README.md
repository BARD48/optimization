# Trusted change lists

`io.trusted_change_list`

## Problem

A site map, a feed or a folder listing states for each item when it changed last. Most items have
not changed, so most visits are wasted. But the dates cannot simply be believed: some sources never
update them, and others write today's date into every line. Believing a wrong date means missing a
change without noticing.

## When to use it

- You follow many items from several sources, and each source has a listing with dates.
- A visit is expensive compared with reading the listing: a request, a download, a conversion.
- A change may be found late if a source stops telling the truth, within a limit you choose.

## Approach

Fetch everything at first, and compare each date with what the visit found. A source that has been
right often enough is believed from then on: its items are left out while their dates lie before the
last visit. One change that was not announced ends that.

## Baseline implementation

[baseline.py](baseline.py), `AskAll`, fetches every item in every round and compares digests.

## Optimized implementation

[optimized.py](optimized.py), `ChangeListTrust`:

1. `must_fetch` answers no only for an item of a trusted source whose stated change lies clearly
   before the last visit.
2. `learn` compares date and content. Announced changes and announced rest count as agreement. A
   change without an announcement sets the source back to zero.
3. Some of the agreements must be *changes*. A source whose dates never move agrees with items that
   never change, and that proves nothing.
4. A date stands for a span of time. A day without a clock time covers the whole day, in any time
   zone. If the last visit lies within the span, the answer is "unknown" and the item is fetched.
5. Each item is visited after `recheck_after` seconds at the latest, whatever its date says.

## Usage

```python
from velopt.io import ChangeListTrust

trust = ChangeListTrust(min_sample=3, min_changes=1)
day = 86_400.0
visits = [  # stated date, whether the content had changed since the visit on 10 May 2024
    ("2024-05-14", True),
    ("2024-02-01", False),
    ("2024-03-01", False),
]
last_fetch = 1_715_342_400.0
for stated, changed in visits:
    assert trust.must_fetch("example.org", stated, last_fetch, now=last_fetch + 7 * day)
    trust.learn("example.org", stated, last_fetch, changed)

print(trust.trusts("example.org"))
print(trust.must_fetch("example.org", "2024-04-01", last_fetch, now=last_fetch + 7 * day))
print(trust.must_fetch("example.org", "2024-05-16", last_fetch, now=last_fetch + 7 * day))
print(trust.state())  # save it, and pass it as state= after a restart
```

| Argument | Meaning |
|---|---|
| `min_sample` | visits that must agree with the dates before a source is believed |
| `min_changes` | how many of them must be changes that the date announced |
| `recheck_after` | seconds after which an item is visited whatever its date says |
| `tolerance` | how far the clock of a source may be off, in seconds |
| `state` | evidence saved by `state()` |

Dates may be ISO 8601 text, `date`, `datetime` or `None`.

## Benchmark

```bash
velopt bench io.trusted_change_list --quick
```

Four sources have the same changes: one states exact times, one whole days, one never updates its
dates, and one always states the present. The changes found in each round must be the same as when
everything is fetched. `fetches` counts the visits.

## Time complexity

O(1) per item and round. The number of visits falls from all items to those that changed, those
whose date says nothing, and the regular rechecks.

## Space complexity

Two numbers for each source. The time of the last visit and the digest of each item are kept by
you, as in the baseline.

## Trade-offs

- Reading a date costs more than a visit to something in memory. It pays when a visit is a request.
- Sources that state whole days need visits more than a day apart to prove themselves. With several
  visits a day, a change always falls on the day of the last visit, which counts as unknown, and
  such a source is not believed.
- Sources without changes are never believed, because there is nothing to judge them by.
- If a server supports `ETag` or `If-Modified-Since`, a conditional request is safer than a listing
  and nearly as cheap. The two can be combined.

## Limitations

- **A source that stops updating its dates is noticed only at the next recheck.** Until then its
  changes are missed. `recheck_after` is the limit for that.
- An item that changes between reading the listing and fetching it looks like a false date. That
  costs trust and visits, but no change is lost. Read the listing shortly before the visits.
- A changed item means changed *content*. Remove counters, tokens and dates from pages before you
  compare them, or every source looks like a liar.
- Items that are missing from the listing are not handled here.
- `ValueError` for wrong limits and for a broken state. Dates that cannot be read count as unknown.
- Nothing waits, so it can be used from async code. Threads that share one object need a lock.
- A list in which nearly all dates are the same day usually gives the time of its own making. It can
  be rejected at first sight, before anything is learned from it; this module does not do that.

## Tests

`tests/io/trusted_change_list` covers the sample, contradictions, dates that never move, dates
around the day of a visit with and without a time zone, unreadable dates, rechecks, restarts, and a
source that starts to lie, with a limit on how long a change stays unseen.
