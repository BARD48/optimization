# Remember what a target does not support

`caching.capability_probe`

## Problem

A client talks to several servers and wants to use an option that not all of them know: a newer
protocol field, a compression, a batch size. It tries with the option and falls back when the
server refuses. For a server without the option, each call then costs two requests, for ever.

## When to use it

- An optional feature is refused with an error, and the same call works without it.
- There is no reliable way to ask a target what it supports.
- Many calls go to the same targets.

## Approach

Remember, per target, that the option is not supported. Learn it only from a pair of calls:
refused with the option **and** successful without it. Forget it after some time.

## Baseline implementation

[baseline.py](baseline.py) tries with the option at each call and falls back.

## Optimized implementation

[optimized.py](optimized.py), `CapabilityMemory.call(target, option, with_option, without)`:

1. If the target is known not to support the option, only `without` is called.
2. Otherwise `with_option` is called. If its error cannot mean "unsupported", for example a
   timeout, it is passed on and nothing is learned.
3. If it can, `without` is called. Only when that succeeds is the refusal remembered. If it fails
   too, the request itself was wrong, or the server is in trouble.
4. What one target refuses says nothing about others. Entries expire after `ttl`, so an updated
   server is noticed, and their number is bounded.

## Usage

```python
from velopt.caching import CapabilityMemory


class BadRequest(Exception):
    pass


def send(server, body):
    if "stream" in body and server == "old.example":
        raise BadRequest("unknown field: stream")
    return "ok"


memory = CapabilityMemory(lambda error: isinstance(error, BadRequest), ttl=3600)


def ask(server):
    return memory.call(
        server,
        "stream",
        with_option=lambda: send(server, {"q": 1, "stream": True}),
        without=lambda: send(server, {"q": 1}),
    )


assert ask("old.example") == ask("new.example") == "ok"
assert not memory.may_support("old.example", "stream")  # one request per call from now on
assert memory.may_support("new.example", "stream")
```

In a coroutine, do the same steps with `may_support` before the call and `learn_unsupported` after
the call without the option has succeeded.

## Benchmark

```bash
velopt bench caching.capability_probe --quick
```

Requests go to several targets, half of which refuse an option. The answers must be equal; time
and the number of requests (`requests_sent`) are compared.

## Time complexity

O(1) per call in addition to the calls themselves. A target without the option costs one
additional request per `ttl` instead of one per call.

## Space complexity

At most `max_entries` pairs of target and option.

## Trade-offs

- If a target has a list of its features, ask for that list once instead.
- After an update, a server is used without its new option until the entry expires. A short `ttl`
  finds it sooner and costs more refused calls.
- If all targets support the option there is nothing to gain.

## Limitations

- Both calls must do the same thing, and it must be safe to send the second one after the first
  was refused.
- An option whose value was wrong looks the same as one that is not supported: refused with it,
  accepted without. Validate values before.
- A server that fails for a short time, exactly for the first of the two calls and with an error
  that `refused` accepts, is remembered wrongly until `ttl` is over. Accept as few errors as
  possible.
- The memory belongs to one process and is lost with it.
- Errors of `without`, and errors that `refused` does not accept, reach the caller. `ValueError`
  for limits that are not positive.
- Thread-safe. The calls run outside the lock, so several threads may probe the same target at
  once.

## Tests

`tests/caching/capability_probe` covers support, refusal, errors that teach nothing, two failures
in a row, separate targets and options, expiry, the limit on entries, and threads.
