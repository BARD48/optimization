# A guarded relay in front of a real service

`measurement.guarded_relay`

## Problem

To compare a system before and after a change you need real answers of a paid or shared service.
But a test system may send real data, loop, or spend without a limit.

## When to use it

- A test system must talk to a real service that costs money per call or is shared.
- Test data can be told from real data by a mark that you put into it.
- Two versions are to be compared on the same answers.

## Approach

Point the system under test at a relay. The relay lets a request through only if it is marked as
synthetic and goes to an allowed operation; everything else is answered by a stand-in. What goes
through is paced, counted against a hard budget on disk, and stored. Later runs replay the stored
answers and need no service.

## Baseline implementation

[baseline.py](baseline.py) calls the service directly.

## Optimized implementation

[optimized.py](optimized.py):

1. The check for synthetic data is yours. If it raises or returns anything but `True`, nothing is
   sent. Operations are pairs of method and exact path, so an added query is not allowed.
2. Before a call, a numbered file is created in the store, exclusively. That is the reservation:
   parallel requests and other processes cannot pass the budget, and a restart does not reset it.
3. Status 401, 402 or 403, or several failures in a row, write a `STOPPED` file. The relay stays
   stopped, also after a restart, until a person removes it.
4. An answer replaces its reservation in one step: a recording is whole or there is none.
5. Request headers and bodies are not stored. Of the answer's headers only `content-type` and
   `retry-after` are kept, and secrets of the request are cut out of the stored body. The path is
   stored and logged without its query.
6. `Replay` answers by method, path and body. Equal requests get their answers in the order in
   which they were sent. What does not fit is answered as `missing`.

## Usage

```python
import asyncio
import tempfile

from velopt.measurement import GuardedRelay, RelayReply, RelayRequest, Replay


async def service(request: RelayRequest) -> RelayReply:
    return RelayReply(200, b"answer")  # here: your call to the real service


async def main(store: str) -> None:
    relay = GuardedRelay(
        service,
        store=store,
        allowed=[("POST", "/v1/summarise")],
        is_synthetic=lambda request: request.body.startswith(b"synthetic-test-data"),
        budget=200,
        min_interval=0.5,
    )
    request = RelayRequest("POST", "/v1/summarise", body=b"synthetic-test-data case 1")
    print((await relay.handle(request)).source)
    print((await Replay(store).handle(request)).source)


with tempfile.TemporaryDirectory() as store:
    asyncio.run(main(store))
```

A system that speaks HTTP is pointed at `serve_relay(relay.handle)`, which listens on this computer
only. The `forward` function adds the address of the service and should add the credentials itself,
so that the system under test never holds them.

## Benchmark

```bash
velopt bench measurement.guarded_relay --quick
```

A service of the benchmark's own counts what reaches it. `small` is a short honest run: the same
calls reach the service and the relay only costs. `medium` and `large` are a client that repeats
itself and mixes in unmarked records. `calls_in_second_run` shows what a replay saves.

## Time complexity

O(1) disk operations per call and a hash of the body. The number of used calls is read from the
store when the relay starts.

## Space complexity

One file per forwarded call. A replay holds all recorded answers in memory.

## Trade-offs

- A forwarded call costs several file operations and a flush to the disk. Against a remote service
  that is little; against a fast local one it is not.
- The budget counts calls, not money or tokens. A call with a large body costs more.
- A replay gives the old answers: it shows what your code does with them, not what the service
  would say to a changed request. A change of one byte in a request finds no recording.
- Recorded failures are replayed too.
- For load tests use a stand-in without any real service: `measurement.stand_in_service`. To check
  that a harmful tool aims at a test system: `measurement.target_guard`.

## Limitations

- **The relay is as safe as your check.** A mark somewhere in a body does not make the rest of it
  synthetic. Check the whole request, and best by comparing with the test data you generated.
- It guards only what is sent to it. A system that knows the address of the service and holds
  credentials can go around it.
- Recordings hold the answers, which may repeat what was sent. Secrets are cut out only as they are
  written in the request, not in encoded forms.
- Calls already on their way when the relay stops are completed. A cancelled or crashed call counts
  against the budget and, after a restart, as a failure.
- The record files are the count. Whoever deletes the newest ones, or the whole store, lets their
  calls be made again. One store belongs to one series of runs; pacing holds within one process.
- Streaming answers, chunked bodies and TLS are not part of `serve_relay`.

## Tests

`tests/measurement/guarded_relay` counts what reaches a fake service: unmarked and disallowed
requests, budgets under parallel load, several objects and restarts, every reason to stop, secrets
on disk and in logs, cancellation, broken writes, the order of replayed answers and the HTTP front.
