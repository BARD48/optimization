# Budget in shares

`reliability.budget_shares`

## Problem

A paid service allows so many calls or units a day. All traffic takes from the same number. A bulk
job runs at night, a test loops in the morning, and at noon the first users are told that today's
budget is spent. Worse, some of them are told so at the last step, when everything before it has
been paid for.

## When to use it

- A budget for a day is shared by traffic of different importance.
- Requests take several steps, and the last one decides whether the others were worth anything.

## Approach

Give every kind of traffic a share that the others cannot touch. Leave a part of the total to nobody
and use it only for final steps. Late in the day, what is unused may go to whoever can use it.

## Baseline implementation

[baseline.py](baseline.py) counts one number for each day.

## Optimized implementation

[optimized.py](optimized.py):

1. `shares` names the kinds of traffic and their units. What is missing to `total` is the reserve.
2. `spend(kind, amount)` takes from the kind's own share, all or nothing. `ShareSpent` says how much
   is left and when the next day begins.
3. `spend(kind, amount, final=True)` may go on into the reserve when the share is used up.
4. From `release_at` on, all kinds may use what is left of all shares. The reserve stays closed.
5. `charge.refund()` gives units back, once, and to the day from which they were taken.
   `with budget.charged(...)` does it when the block fails.
6. The numbers are in an SQLite file. Each charge is one short write transaction, so threads and
   processes cannot spend the same unit twice, and a restart forgets nothing.

## Usage

```python
from datetime import time

from velopt.reliability import SharedBudget, ShareSpent

with SharedBudget(
    "budget.sqlite",
    total=1000,
    shares={"users": 700, "bulk": 200, "tests": 20},  # 80 for final steps
    release_at=time(21),
) as budget:
    budget.spend("users", 3)
    try:
        with budget.charged("users", 1, final=True):
            raise ConnectionError("not billed")
    except ConnectionError:
        print("refunded")
    try:
        budget.spend("tests", 50)
    except ShareSpent as error:
        print(error.kind, "may use", error.left, "until", error.resets_at)
    print(budget.spent_today())
```

## Benchmark

```bash
velopt bench reliability.budget_shares --quick
```

One simulated day of users, a bulk job and tests on a budget that is too small for all. Compare who
fails, and how many requests fail at their last step.

## Time complexity

One transaction for each charge, with work for the kinds of one day only.

## Space complexity

One row for each kind and day; days older than a month are dropped.

## Trade-offs

- A share that is not used is lost for the others until `release_at`, or for the whole day without
  it. Shares that are far from what the kinds need waste budget.
- Each charge writes to a file. Charge for a whole step, not for every small unit.
- If there is only one kind of traffic, a single number does; keep the last step safe with
  `concurrency.reserve_final_step`.

## Limitations

- For the processes of one machine. Several machines need a database that they share.
- `final=True` is a matter of trust. If every step says it, there is no reserve.
- A change of the wall clock back to yesterday brings yesterday's numbers back.
- If the file cannot be written, `sqlite3.Error` is raised. Decide whether to let the call through.
- The last charges before a power failure may be forgotten.
- `ValueError` for shares above the total, amounts below 1, unknown kinds and a clock without a
  zone.
- Thread-safe. Calls wait for each other, and up to `timeout` seconds for other processes: use a
  thread in an event loop.

## Tests

`tests/reliability/budget_shares` covers shares, the reserve, the release, midnight in another
zone, refunds, a changed budget, restarts, and threads with several connections that must not get
more than there is.
