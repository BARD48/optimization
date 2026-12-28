# Run only the changed steps of a pipeline

`caching.changed_step_replay`

## Problem

A result is made in steps: read, clean, count, format. Somebody changes the title, or the last
step fails, and everything runs again from the beginning, although the expensive first steps would
give the same outputs as before.

## When to use it

- A pipeline is run again and again with small changes, or continued after a failure.
- Its steps are functions of their inputs, and some of them are expensive.
- Outputs are plain values, or you can give a digest function for them.

## Approach

Keep the output of each step under a digest of its code version and its inputs. In the next run a
step whose digest is known is not run; its output is taken instead.

## Baseline implementation

[baseline.py](baseline.py) runs all steps in the given order.

## Optimized implementation

[optimized.py](optimized.py):

1. The steps are ordered so that each comes after what it needs. Unknown needs, double names and
   circles are found before anything runs.
2. For each step a key is made of its name, its version and the digests of its inputs, in order.
3. A known key means that the kept output is used. Otherwise the step runs and its output is kept
   at once, so a later failure does not lose it.
4. The key contains digests of the inputs' **values**. If a step runs again but its output is the
   same as before, the steps after it are not run.
5. The number of kept outputs is bounded; the least recently used one goes first.

## Usage

```python
from velopt.caching import Step, StepRunner

runner = StepRunner(max_outputs=500)


def pipeline(size):
    return [
        Step("words", str.split, ("text",)),
        Step("longest", lambda w: sorted(w, key=len)[-size:], ("words",), version=f"size {size}"),
        Step("line", lambda words, title: f"{title}: {' '.join(words)}", ("longest", "title")),
    ]


inputs = {"text": "a bb ccc dddd", "title": "words"}
outputs, executed = runner.run(pipeline(2), inputs)
assert outputs["line"] == "words: ccc dddd" and executed == ("words", "longest", "line")

outputs, executed = runner.run(pipeline(2), {**inputs, "title": "long words"})
assert executed == ("line",)
outputs, executed = runner.run(pipeline(1), inputs)
assert executed == ("longest", "line")
```

The `version` contains the setting `size` here, because the function uses it without getting it as
an argument. Passing such values as inputs is the safer way.

## Benchmark

```bash
velopt bench caching.changed_step_replay --quick
```

A pipeline over texts runs five times with a small change each time. All outputs of all runs must
be equal; time and the number of steps that ran (`steps_executed`) are compared.

## Time complexity

One digest per value that a step needs, O(size of the value), plus the steps that run. The
baseline runs all steps.

## Space complexity

Up to `max_outputs` outputs stay in memory. Large outputs need a smaller limit; the limit counts
outputs, not bytes.

## Trade-offs

- For cheap steps with large inputs, the digest costs more than running the step. Join such steps
  into one.
- The first run is slower than without the runner, by the digests.
- A forgotten change of `version` gives old outputs without an error. Derive the version from
  something that changes by itself, such as a digest of the source file, if several people work on
  the code.

## Limitations

- Steps must not change their arguments, use the time, random numbers or files that are not named
  as an input. Pass a file's digest as an input.
- Outputs are shared between runs: do not change them.
- `plain_digest` takes text, bytes, numbers, `None`, lists, tuples and dictionaries. Other types
  raise `TypeError` when a later step needs them; pass `digest=` for those. An output that no step
  needs can be of any type.
- An exception of a step reaches the caller with a note that names the step; the outputs before it
  are kept.
- `ValueError` for a pipeline that cannot run and for `max_outputs` below 1.
- Steps run one after the other in the calling thread. Several threads may use one runner; two of
  them can run the same step at once.
- Outputs are lost with the process. For results that should survive, see
  [content_store](../content_store/README.md).

## Tests

`tests/caching/changed_step_replay` compares with full runs on random pipelines under random
changes, checks exactly which steps run, and covers failures and continuation, values that look
alike, wrong pipelines, eviction and threads.
