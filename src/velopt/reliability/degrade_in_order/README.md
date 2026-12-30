# Degrade in order

`reliability.degrade_in_order`

## Problem

A request is put together from many results, each of them found with time and money. At the end it
is too large for its consumer. It fails, and everything that was paid for is lost, or something is
cut on a guess, and nobody knows what is missing.

## When to use it

- The consumer has a limit of size, and requests grow while they are put together.
- Some parts matter more than others, and the consumer can ask for a part again by its name.

## Approach

Write down in advance what is given up first, second and third. Start when the consumer refuses, or
earlier if an estimate says that it will. Stop as soon as the request fits.

## Baseline implementation

[baseline.py](baseline.py) throws the older half of the parts away after each refusal.

## Optimized implementation

[optimized.py](optimized.py):

1. A request is a list of `RequestPart`. Parts marked `essential` are never touched.
2. A `Ladder` holds the steps in order. Three are included: `page_largest` keeps the beginning of
   the largest part, `stop_gathering` leaves out what serves only to find more, and
   `notes_for_oldest` replaces the oldest results by a note with their name.
3. `ladder.start(parts)` gives a `Descent`. Send its `parts`; if they are refused, call `refused()`
   and send again. Each step is taken once, and `applied` reports those that had an effect.
4. If the refusal says how many units it counted and how many it takes, pass both on. The steps then
   go only as far as needed.
5. What `ladder.learn(characters, units)` was told makes an estimate for later requests. If a
   request is over it, the steps begin before anything is sent.
6. If no step is left, `NothingLeft` says how large the request still is and what was tried.

## Usage

```python
from velopt.reliability import (
    Ladder,
    RequestPart,
    notes_for_oldest,
    page_largest,
    stop_gathering,
)

ladder = Ladder([page_largest(2000), stop_gathering(), notes_for_oldest(keep=2)])


def consumer(parts):
    size = sum(len(part.text) for part in parts)
    if size > 3000:
        raise OverflowError(size)
    return f"answered from {size} characters"


descent = ladder.start(
    [
        RequestPart("question", "What changed?", essential=True),
        RequestPart("report", "a long report " * 400),
        RequestPart("notes", "some notes " * 80),
    ]
)
while True:
    try:
        print(consumer(descent.parts))
        break
    except OverflowError as refusal:
        descent.refused(units=refusal.args[0], capacity=3000)
print(descent.applied)
```

## Benchmark

```bash
velopt bench reliability.degrade_in_order --quick
```

Requests of different sizes for a consumer with a fixed capacity. The essential part has to arrive
with both ways. Compare how much is sent, how many refusals it takes and how many results vanish
without a trace.

## Time complexity

O(parts) for each step, and O(parts²) for `notes_for_oldest`, which copies the list for each note.

## Space complexity

O(parts). Texts that are not cut are shared with the original request.

## Trade-offs

- A cut answer is still a worse answer. If requests are often too large, gather less.
- Notes help only a consumer that can ask again. For another one they are wasted characters.
- If the consumer tells its capacity and counts like you do, compute the size beforehand; then you
  need the steps, but no refusals.

## Limitations

- Sizes are estimated from the number of characters. Texts of another kind or language have another
  ratio, so the estimate takes the highest of the last twenty reports and a margin.
- The consumer has the last word: a request that is too large only by the estimate is returned
  after the last step, without an error.
- `apply` functions of your own get a list and return one. `ValueError` if they change an essential
  part.
- `ValueError` for steps with the same name, sizes, margins and capacities that make no sense.
- A `Descent` belongs to one request. A `Ladder` may be shared by threads.

## Tests

`tests/reliability/degrade_in_order` covers refusals with and without numbers, the estimate, wrong
estimates, steps without effect, requests that cannot be cut, careless steps, and random requests
whose essential parts and names must survive.
