# Unusable is not empty

`reliability.unusable_is_not_empty`

## Problem

A parser fails and the code returns an empty list, so that the page still shows. From then on a
broken partner looks like one that has nothing to say. Users read "no results", clean-up jobs delete
what "no longer exists", and no log mentions a failure.

## When to use it

- Answers come from something that can send nonsense: a service, a language model, a device, a file.
- "Nothing there" and "could not read it" lead to different actions.

## Approach

Give the outcome three explicit cases: `Ok` with items, `Empty`, and `Unusable` with a reason. Make
the caller handle all three. If a repair is possible, try it a limited number of times and count it.

## Baseline implementation

[baseline.py](baseline.py) catches what the parser raises and returns `[]`.

## Optimized implementation

[optimized.py](optimized.py):

- `interpret(raw, parse)` turns a parser that raises into one of the three outcomes. With `repair`,
  a function that gets the text and the reason, it tries again up to `max_repairs` times.
- `resolve(outcome, ok=..., empty=..., unusable=...)` needs a function for each case. A `match`
  statement works as well, and a type checker reports a case that was forgotten.
- `str` and `repr` of an outcome show counts and the reason, never the content.

## Usage

```python
import json

from velopt.reliability import interpret, resolve


def parse(raw):
    return json.loads(raw)["results"]


for raw in ('{"results": ["tea"]}', '{"results": []}', '{"results": ["te'):
    outcome = interpret(raw, parse)
    print(outcome)  # safe to log
    resolve(
        outcome,
        ok=lambda items: print("show", items),
        empty=lambda: print("say that nothing matches"),
        unusable=lambda reason: print("say that the search is not working"),
    )
```

Run the example with `velopt demo reliability.unusable_is_not_empty`.

## Benchmark

```bash
velopt bench reliability.unusable_is_not_empty --quick
```

A mixture of full, empty, cut and malformed answers. The items must be the same with both. Reported
is how many answers looked empty and how many of them are known to be unusable.

## Time complexity

That of `parse`, at most `max_repairs + 1` times, plus the repairs.

## Space complexity

The items, once.

## Trade-offs

- Three cases need three decisions. Where an empty result and a failure really lead to the same
  action, a list is simpler.
- A repair that asks the partner again costs as much as the first answer. Allow few.

## Limitations

- It can only tell what `parse` notices. A partner that sends an empty list by mistake looks empty.
  Let the parser check what it can, and raise `UnusableAnswer("reason")`. For an answer that was cut
  at a size limit this means: drop the last, incomplete unit, and if the answer announces results but
  none could be read, raise instead of returning an empty list.
- The reason of `UnusableAnswer` gets into logs: use short codes, not parts of the answer. Of other
  exceptions only the name of the type is kept.
- Only the listed parser errors count as unusable. Others, such as `ConnectionError` from inside
  `parse`, reach the caller.
- No shared state; safe from threads. `interpret` is synchronous: a `repair` that awaits something
  needs its own loop around `interpret`.
- For a figure whose source may be switched off or hold too little history, see
  [stated_coverage](../stated_coverage/README.md).

## Tests

`tests/reliability/unusable_is_not_empty` covers each case, every kind of parser error, wrong return
values, the bound on repairs, failing repairs, that no content gets into logs, and that no case can
be left out.
