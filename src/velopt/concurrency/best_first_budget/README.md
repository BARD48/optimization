# Best-first search with a budget

`concurrency.best_first_budget`

## Problem

A search follows links: pages, references, related records, moves. Each step costs a request or a
query, so only a number of steps is allowed. Breadth first takes the nodes in the order in which
they were found and spends most of the budget near the start, on nodes that nobody wants.

## When to use it

- The whole graph is too large or too expensive to visit.
- Something cheap tells more or less how promising a node is before it is visited: its title, the
  text of the link, a distance, a similarity.
- An incomplete answer in time is better than a complete one too late.

## Approach

Keep the frontier as a priority queue and visit the best known node next. Stop at a number of
visits or at a moment, and say which it was.

## Baseline implementation

[baseline.py](baseline.py) uses a first-in-first-out queue.

## Optimized implementation

[optimized.py](optimized.py):

1. Scores a node once, when it is first seen, and puts it on a heap. Equal scores keep the order
   in which the nodes were found, so the same graph always gives the same path.
2. Takes the best node, expands it and notes its new neighbours, until the frontier is empty or
   `budget` nodes have been expanded.
3. Looks at `deadline` before each step and also cancels a step that is running when it passes.
4. Remembers at most `max_seen` nodes, counting the others in `left_out`.

With a budget that suffices it visits exactly the nodes that an exhaustive search visits.

## Usage

```python
import asyncio

from velopt.concurrency import explore

links = {"start": ["dull", "gold mine"], "gold mine": ["gold nugget"], "dull": ["duller"]}


async def fetch(page):
    return links.get(page, [])


async def main():
    deadline = asyncio.get_running_loop().time() + 5.0
    found = await explore(
        ["start"], fetch, lambda page: "gold" in page, budget=3, deadline=deadline
    )
    print(found.visited, found.stopped)


asyncio.run(main())
```

| Argument | Meaning |
|---|---|
| `start` | the first nodes |
| `expand` | async function: visit a node, return its neighbours |
| `score` | plain function, higher is better; asked once for each node |
| `budget` | at most so many nodes are expanded |
| `deadline` | a moment in `loop.time()`; default: none |
| `max_seen` | at most so many nodes are remembered; default 100,000 |

## Benchmark

```bash
velopt bench concurrency.best_first_budget --quick
```

A made-up web in which pages link mostly to pages of similar relevance, and guesses with errors.
With a full budget both ways must visit the same pages. `relevant_found` is what a tenth of the
budget brings.

## Time complexity

O((V + E) + V log V) for V nodes seen and E links followed. The heap costs the logarithm that a
plain queue does not have; next to a request it does not matter.

## Space complexity

O(`max_seen`).

## Trade-offs

- It is as good as `score`. If the guess says nothing, it is a slower breadth-first search.
- It follows a good trail far away from the start and may miss something close by. Add the depth to
  the score, as a cost, if that matters.
- When the whole graph is visited anyway, the order brings nothing.

## Limitations

- One node is expanded at a time. For more, let `expand` start its requests early, or run several
  searches with parts of the budget and the same `deadline`.
- The first score counts. If a better way to a known node is found later, its score stays. This is
  no shortest-path search.
- The budget is for one call. If yours lasts over several runs and holds items, a better newcomer
  may push out the worst held one; let ties keep the holder, and never push out items marked as
  essential. `explore` holds nothing between calls.
- Nodes must be hashable. An error in `expand` or `score` ends the search and is raised; catch it
  inside `expand` if a failed node should only be skipped.
- An `expand` that never waits cannot be cancelled in the middle by the deadline.
- `ValueError` for a negative budget, `max_seen` below 1, or a score that is not a number.
- Each call has its own state, so calls can run at the same time on one event loop.

## Tests

`tests/concurrency/best_first_budget` compares random graphs with an exhaustive search and with a
slow but obvious choice of the best node, and covers ties, budgets, deadlines, the bound on
remembered nodes, errors and cancellation.
