# Park a step until a person decides

`reliability.park_for_decision`

## Problem

A run that needs a person's answer keeps its connection, its slot and its memory while it waits,
sometimes for hours. A restart of the service loses it.

## When to use it

- A step of a job or request needs approval, a choice or a second pair of eyes.
- The answer may take longer than anybody should hold resources, or outlive a deployment.
- What follows the decision can run on its own from stored inputs.

For a job of many steps that goes on by itself after a crash, use `reliability.resumable_steps`;
for work handed to workers that may die, use `reliability.leased_jobs`; take this one when the run
must stop until a particular person says yes.

## Approach

Store the prepared step: which action, its checked inputs, who may decide and until when. End the
run. The decision starts a short continuation that performs the step once.

## Baseline implementation

[baseline.py](baseline.py), `WaitInRequest`, keeps a place and the request's context until the
answer arrives.

## Optimized implementation

[optimized.py](optimized.py), `DecisionStore`:

1. `park` checks the inputs and writes the record to SQLite.
2. A digest over action, definition, inputs, deciders and expiry is shown to the person and must
   come back with the answer.
3. `decide` moves the record from `waiting` in one transaction, so only one answer wins.
4. The step runs outside the transaction. Its end is `done`, `failed` (it raised `StepFailed`) or
   `unknown` (anything else, or no end within `run_limit`).

## Usage

```python
import tempfile
from pathlib import Path

from velopt.reliability import Action, DecisionStore

actions = {"delete": Action(lambda name: f"{name} deleted", definition="delete-v1")}
with tempfile.TemporaryDirectory() as folder:
    with DecisionStore(Path(folder) / "decisions.db", actions) as store:
        shown = store.park("delete", "old-project", deciders={"ana"}, ttl=3600)
        # The request ends here. Later, in any process, ana answers:
        record = store.decide(shown.id, by="ana", approve=True, digest=shown.digest)
        print(record.state, record.result)
```

Run the example with `velopt demo reliability.park_for_decision`.

## Benchmark

```bash
velopt bench reliability.park_for_decision --quick
```

A number of runs each need an answer. Both variants must produce the same results. The figure to
look at is `peak_contexts_held`: the request contexts that exist at the same time.

## Time complexity

O(size of the inputs) for parking and for a decision, plus the step.

## Space complexity

One row per record on disk; nothing in memory between park and decision.

## Trade-offs

- Every park and decision is a synced write, so it is slower than waiting in memory when answers
  come within seconds and there are few of them.
- The code after the question has to be a function of stored inputs, not a continuation of local
  state.

## Limitations

- At most once: an `unknown` record is never run again by this class. Look at the outside system
  and, if wanted, park a new record.
- The definition string is yours to change when the action changes; the code is not inspected.
- Authentication of the deciding person is the caller's job. `status` does not check who asks.
- `ValueError` for empty deciders, a non-positive ttl and inputs that are not JSON; `KeyError` for
  unknown actions and ids; refusals are subclasses of `DecisionError`.
- Thread-safe; processes of one machine may share the file. `decide` blocks while the step runs;
  from asyncio use `asyncio.to_thread`. Old rows are not removed.

## Tests

`tests/reliability/park_for_decision` uses an injected clock. It covers a restart between park and
decision, who may decide, expiry, changed definitions and tampered inputs, racing decisions and
steps that fail, raise or never end.
