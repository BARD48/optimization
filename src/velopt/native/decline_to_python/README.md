# A fast route that may decline

`native.decline_to_python`

## Problem

A program tries a compiled function first and falls back to Python when that does not work. The
simple way to fall back is to call the whole operation again. Then the request body is read twice,
the message is taken from the queue twice, or the second read finds nothing. And nobody notices how
often it happens.

## When to use it

- A fast implementation covers the ordinary input, and a slower one covers everything.
- Getting the input has a cost or a side effect: a socket, a queue, a file, a counter.
- You want to see how much of the traffic the fast route really handles, and why not the rest.

## Approach

Separate the reading from the answering. Read once, offer the bytes to the fast route, and give the
same bytes to the general route if the first one declines. Count each outcome with its reason.

## Baseline implementation

[baseline.py](baseline.py) wraps the fast route in `try` and repeats the operation, read included, if
it fails.

## Optimized implementation

[optimized.py](optimized.py): `NativeFirst(native, python)` is a callable that

1. calls `read()` once;
2. asks `native(body)`. `None` means "declined". An `Exception` means the same, because the fast
   route is not trusted to judge what an error is;
3. asks `python(body)` with the same object, and passes on whatever it returns or raises;
4. counts the route: `native`, `declined`, `absent`, or `failed: <type>`.

`native_function(name)` looks a function up in the extension and returns `None` where it is missing,
which `NativeFirst` accepts as "this route does not exist here".

## Usage

```python
import json

from velopt.native import NativeFirst, native_function

find = native_function("find_member")


def native(body):
    span = find(body, "id")
    return None if span is None or span[0] < 0 else json.loads(body[span[0] : span[1]])


read_id = NativeFirst(native if find else None, lambda body: json.loads(body)["id"])
assert read_id(lambda: b'{"id": 7, "tags": []}') == 7
print(read_id.counts())  # {'native': 1}, or {'absent': 1} without the extension
```

Run the example with `velopt demo native.decline_to_python`.

## Benchmark

```bash
velopt bench native.decline_to_python --quick
```

One body in four is of a kind the fast route declines. The observed figure is what matters: how
often each body is read. The fast route is a stand-in in Python, so the result does not depend on
the extension. The time only shows that dispatching and counting cost little.

## Time complexity

One read, and one or two attempts for each body. The baseline reads a declined body twice.

## Space complexity

The body is kept until the answer is there. The counters hold one number for each reason.

## Trade-offs

- The whole body is in memory at once. If the general route could work on a stream, this gives
  that up.
- A declined body costs the fast route's attempt as well. If `counts()` shows that most are
  declined, remove the fast route.
- Around a function that takes less than a microsecond, the dispatcher is most of the work. Use it
  where a body is large or its source is slow.

## Limitations

- `native` must be free of side effects, or an attempt that fails half way leaves them behind.
- `None` always means "declined". If `None` is a possible answer, wrap it, for example in a tuple.
- Exceptions of the Python route are passed on unchanged. An exception of the fast route is not
  shown, only counted by its type.
- `KeyboardInterrupt`, `SystemExit` and `asyncio.CancelledError` are not caught. A panic in Velopt's
  own extension is contained there and arrives as `None`; PyO3's `PanicException` from other
  extensions is no `Exception` and passes through.
- Nothing here can catch a crash of native code: an abort or a memory fault ends the process.
- One object can be shared by threads. It does not wait by itself; `read` may.

## Tests

`tests/native/decline_to_python` counts the reads, checks that both routes get the same object, that
errors of the general route and cancellation pass through, and that the counters add up when many
threads share one dispatcher.
