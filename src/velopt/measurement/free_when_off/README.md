# Trace points that are free when off

`measurement.free_when_off`

## Problem

Tracing is switched off, and the service still pays for it: every trace point reads the clock,
formats its attributes, builds a record, and hands it to an exporter that is not there. In the end
somebody removes the trace points, and they are missing when they are needed.

## When to use it

- Trace points sit in code that runs often, and are exported seldom or for a sample of processes.
- Some attributes cost something: sizes, joined texts, summaries.
- You write a library and do not know whether its users trace at all.

## Approach

Decide first, build later. Without an exporter, every trace point gets the same span object, which
does nothing. Attributes that cost something are passed as functions, and are called only when a
record is really exported.

## Baseline implementation

[baseline.py](baseline.py) builds the record and then looks for an exporter.

## Optimized implementation

[optimized.py](optimized.py):

1. `Tracer.span` looks at one attribute. If there is no exporter it returns a shared object whose
   methods return at once.
2. With an exporter, the span reads the clock at both ends and keeps the attributes as given.
3. At the end, attributes that are functions are called, and the record goes to the exporter.
4. Whatever goes wrong in an attribute or in the exporter is counted in `lost` and never reaches the
   traced code.

## Usage

```python
from velopt.measurement import Tracer

tracer = Tracer()  # off


def total(values):
    with tracer.span("total", count=len(values), sample=lambda: repr(values[:3])) as span:
        result = sum(values)
        span.set("result", result)
    return result


total([1, 2, 3])  # nothing is built
tracer.export = print  # on: any function that takes a SpanRecord
total([1, 2, 3])
```

## Benchmark

```bash
velopt bench measurement.free_when_off --quick
```

Tracing is off in all variants, and all must return the same results. The third variant has no trace
points at all and shows what is left to gain. `records_built` and `attributes_formatted` count the
work that was done for nobody.

## Time complexity

O(1) for a trace point that is off, plus what Python needs to pass the arguments.

## Space complexity

O(attributes) for a moment. Off, no span object is created.

## Trade-offs

- Off is cheap, not free: the call, the `with` block and the arguments remain. In a loop of very
  small steps, trace the loop and not the step.
- A function for an attribute costs a little too. Pass plain values as they are.
- If tracing is always on, there is nothing to gain here.

## Limitations

- An attribute given as a function is called at the end of the span: it sees the state of that
  moment. A value that is itself callable must be wrapped in a function.
- The exporter runs in the traced thread. Make it hand records to a queue if it is slow.
- Spans do not know their parents, and nothing is sent anywhere: this is the trace point, not a
  tracing system.
- Safe for threads as far as the exporter is; `lost` may miss a count when threads fail at once.
- Exceptions of the traced code pass through, and their type is recorded.

## Tests

`tests/measurement/free_when_off` checks that traced code behaves the same on and off, that one
shared object is handed out and attributes are never called while off, what is exported, and that
failing attributes and exporters do no harm.
