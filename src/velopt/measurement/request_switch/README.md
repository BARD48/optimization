# Switch per request

`measurement.request_switch`

## Problem

The old and the new version are built, started and measured one after the other. The second one
finds warm disks, another set of connections and an afternoon instead of a morning. The change is
one function; the comparison is between two programs.

## When to use it

- Two variants of a step, a setting or an algorithm are compared in a running service.
- Requests can carry a mark: a header, a parameter, a test user.
- Both variants can live in one build.

## Approach

Put both variants into one program and let each request choose. Requests of both kinds can then be
sent in turns, in the same minute, to the same caches and pools. The choice travels in a context
variable, so functions in between need no extra parameter.

## Baseline implementation

[baseline.py](baseline.py) builds one program for each variant.

## Optimized implementation

[optimized.py](optimized.py), the class `Switchable`:

1. `use(name)` sets the choice for a block and puts the old one back at its end, also after an
   error.
2. `current()` returns the variant of the request that is being handled.
3. An unknown name gives the default and is counted in `unknown`.
4. `use` yields the name that is really used, for the log and the answer.
5. `counts()` and `shares()` tell how many requests each variant got.

## Usage

```python
from velopt.measurement import Switchable

chunk_size = Switchable("chunk size", {"small": 100, "large": 1000}, default="small")


def work(text):
    size = chunk_size.current()
    return [text[at : at + size] for at in range(0, len(text), size)]


def handle(request):
    with chunk_size.use(request.get("x-variant")) as used:
        return used, len(work("x" * 2000))


for request in ({"x-variant": "large"}, {}, {"x-variant": "huge"}):
    print(handle(request))
print(chunk_size.shares(), "unknown:", chunk_size.unknown)
```

## Benchmark

```bash
velopt bench measurement.request_switch --quick
```

The same requests go to two builds and to one program with a switch, and must get the same answers.
`documents_loaded_twice` counts work that one arm did and the other could not profit from.

## Time complexity

O(1) for each request and each call of `current`.

## Space complexity

O(variants), one context value for each request.

## Trade-offs

- Variants that share caches also help each other. If warming the cache *is* the difference, run
  them apart, from equal states: see `measurement.arm_state_reset`.
- Changes of the interpreter, of a library or of the memory layout cannot be switched per request.
- Take the switch out when the decision is made. A forgotten variant is a second program to test.

## Limitations

- **What is computed once for all requests does not follow the switch**, such as a value read with
  `current()` while a module is loaded.
- Threads started by hand and `executor.submit` do not inherit the choice. Use `asyncio.to_thread`,
  or run `contextvars.copy_context().run` in the thread.
- Do not let anybody from outside choose a variant that has not been released. Check who is asking
  before you pass on the header.
- Inside a generator that is read by somebody else, `use` would leak into the reader. Choose around
  the reading, not in the generator.
- A nested `use` counts as another request. `ValueError` if the default is not a variant.

## Tests

`tests/measurement/request_switch` interleaves many tasks and threads and checks that no choice
leaks, and covers nesting, errors, unknown names, inheritance and the counts.
