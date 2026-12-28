# Stop without progress

`concurrency.no_progress_stop`

## Problem

A search works in rounds: it searches, builds better terms from what it found, and searches again.
The number of rounds is fixed, because some questions need many. For most questions the last
rounds return what is known already, and each of them costs as much as the first.

## When to use it

- Each round is expensive: a query over much data, a crawl, a call to a paid service.
- The results of a round can be compared with those of the rounds before.
- Results are often the same thing in slightly different writing.

## Approach

Count what is really new in each round. After a few rounds without anything new, stop, or tell the
caller to try another strategy first.

## Baseline implementation

[baseline.py](baseline.py) runs a fixed number of rounds.

## Optimized implementation

[optimized.py](optimized.py):

1. Each result is brought into a normal form. The default, `same_words`, ignores case, spacing
   and punctuation, but keeps the sign and the separators of numbers: 3.5, 35 and -3.5 differ.
2. Of the normal form only a digest of 16 bytes is kept.
3. A round with fewer than `least_new` new digests is empty. The order of the results plays no part.
4. After `patience` empty rounds in a row the answer is `CHANGE`, as often as `changes` allows, and
   then `STOP`. `most_rounds` remains as the last limit.
5. Every report has a `reason`.

## Usage

```python
from velopt.concurrency import NextStep, NoveltyGate


def search(round_number):
    return [f"note {n}" for n in range(min(round_number * 2, 6))]


gate = NoveltyGate(patience=2, most_rounds=20)
for number in range(1, 21):
    report = gate.round(search(number))
    if report.step is NextStep.STOP:
        print(f"stopped after round {number}: {report.reason}")
        break
```

For results that are not texts pass `normal`, a function that returns a text for each result, for
example its key.

## Benchmark

```bash
velopt bench concurrency.no_progress_stop --quick
```

Searches that go on from what they found, with a fixed number of rounds and with the gate. Both
must find the same notes. `rounds` is the total over all searches.

## Time complexity

O(size of the results) for each round.

## Space complexity

O(different results), a digest for each, at most `remember` of them.

## Trade-offs

- An empty round is a sign and not a proof. If a later round would have found something after
  `patience` empty ones, it is lost. Take a larger `patience` where that matters.
- The first empty rounds are still paid for. With only two or three rounds in all, there is
  nothing to save.
- If the rounds are cheap, a fixed number is simpler.

## Limitations

- `same_words` compares words, not meaning. The same fact in other words counts as new, and so do
  `1,000` and `1000`.
- It treats texts that differ only in punctuation as equal. If that matters, pass your own `normal`.
- When more than `remember` results are known, old ones may count as new again. That can cost extra
  rounds and never ends the search too early.
- `ValueError` for limits that make no sense. Errors of `normal` or of the results are raised, and
  the round is then not counted.
- One gate belongs to one search. It is not thread-safe.

## Tests

`tests/concurrency/no_progress_stop` covers order and spelling, numbers that must stay different,
patience, the change of strategy, limits, bounded memory, and random rounds against a simple model.
