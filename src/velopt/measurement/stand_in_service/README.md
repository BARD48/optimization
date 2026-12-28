# Stand-in service

`measurement.stand_in_service`

## Problem

Your program depends on a remote service that costs money for each call or refuses more than so many
calls a minute. A load test against it is expensive and measures its limits. A mock with a fixed
reply measures nothing: it answers at once, never says "too many", and so a client without back-off
passes every test.

## When to use it

- Load tests of code that calls a paid, slow or limited service.
- Tests of retry, back-off, queueing and circuit breaking.
- To find out what happens when the service gets slower or fails for one request in ten.

## Approach

Run a small fake on this computer that has what matters for the load: the time to answer, both
kinds of limits, and failures. All of it is fixed by the arguments and a seed.

## Baseline implementation

[baseline.py](baseline.py) returns a fixed reply at once.

## Optimized implementation

[optimized.py](optimized.py):

1. Refuses with 503 when `concurrency` requests are already being worked on.
2. Refuses with 429 when `per_window` requests were accepted in the last `window` seconds, with the
   number of seconds after which a place is free. The window slides: the limit holds for every
   stretch of that length. Refused requests do not count towards it.
3. Waits for `latency` seconds. A function may draw the time from a seeded generator.
4. Fails a share of the requests with 500. Which ones follows from the seed and the number of the
   request, so a run can be repeated.
5. Otherwise calls `answer(body)`. It can do real work, so replies have the right shape and size.
6. Counts everything in `counts`.

`await service.start()` adds an HTTP front on `127.0.0.1` and returns its address, for clients that
bring their own connection handling.

## Usage

```python
import asyncio

from velopt.measurement import StandInService


async def main() -> None:
    async with StandInService(bytes.upper, latency=0.01, concurrency=2) as service:
        replies = await asyncio.gather(*(service.handle(b"text") for _ in range(3)))
        print([(reply.status, reply.body) for reply in replies])
        print("address for an HTTP client:", await service.start())
        print(service.counts)


asyncio.run(main())
```

## Benchmark

```bash
velopt bench measurement.stand_in_service --quick
```

A polite client must get the same replies from both. Then an eager one asks: `refusals_seen` is what
the test finds out about it. Everything runs on simulated time.

## Time complexity

O(1) amortised for a request, plus `answer` and the latency.

## Space complexity

O(`per_window`) times of accepted requests and one connection with its body per client.

## Trade-offs

- The stand-in knows only what you tell it. Take latency and limits from the documentation or from
  measurements of the real service, and check them against it now and then.
- It uses processor time on the same computer. With high loads, give it a process of its own.
- Latency does not grow with load by itself. For a service that becomes slower when busy, let the
  `latency` function look at what you want to imitate.

## Limitations

- HTTP/1.1 with `Content-Length` only: no TLS, no chunked bodies, no streaming answers, and every
  path and method is answered alike. It is for tests and listens on this computer only.
- Some services answer 429 for both limits, count refused requests, or use fixed windows. Then the
  number of accepted requests differs near the limit.
- Latency is accurate to the clock of the event loop, which can be coarse on some systems.
- `answer` runs on the event loop: heavy work there blocks other requests. Its exceptions leave
  `handle`, or end the connection and are logged when they happen behind the HTTP front.
- Use one service from one event loop. `ValueError` for limits below 1 and for negative times.

## Tests

`tests/measurement/stand_in_service` compares the window with a plain count over random arrivals,
checks the concurrency limit, repeated seeds, cancellation and the counters on simulated time, and
speaks HTTP to it: kept connections, refusals, malformed requests and closing with open requests.
