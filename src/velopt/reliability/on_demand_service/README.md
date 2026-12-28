# On-demand service

`reliability.on_demand_service`

## Problem

A local service is heavy and rarely used: a converter, a model, a browser. It is started with the
application, because it might be needed, and then holds its memory day and night.

## When to use it

- The service is used in bursts with long pauses in between.
- Its memory is needed elsewhere, and the first caller after a pause can wait for a start.
- It listens on a TCP port of this machine.

## Approach

Put a small relay in its place. The first connection starts the service, waits until it is ready
and is then passed on. When nothing has been in flight for some time, the service is stopped.
Clients see one address that is always there.

## Baseline implementation

[baseline.py](baseline.py) starts the service at the beginning and keeps it until the end.

## Optimized implementation

[optimized.py](optimized.py):

1. A start or a stop is one task that belongs to the service. Whoever needs the service waits for
   that task, so there is never a second start, and a caller that gives up does not end the start
   for the others.
2. Each connection counts as work in flight. The idle time begins when the count reaches zero and
   is called off by the next connection. A request that arrives during a stop waits for its end and
   then causes a new start, so there are never two processes.
3. If the service does not become ready in time or ends during its start, the process is ended and
   the waiting clients get a "503, try again" answer. The next connection starts it anew.
4. Before a connection is passed on, the process is looked at. A crashed one is started again.
5. Bytes are passed on in both directions without looking at them, so streams and any protocol on
   top of TCP work.
6. `close` breaks off whatever is going on, asks the process to end and kills it if it does not.

## Usage

```python
import asyncio
import sys
from velopt.reliability import OnDemandService


def command(port: int) -> list[str]:
    return [sys.executable, "-m", "http.server", str(port), "--bind", "127.0.0.1"]


async def main() -> None:
    async with OnDemandService(command, idle=300, stderr=-3) as service:  # -3 is DEVNULL
        port = await service.listen()  # give this port to the clients
        print(service.running)
        reader, writer = await asyncio.open_connection("127.0.0.1", port)
        writer.write(b"HEAD / HTTP/1.0\r\n\r\n")
        print((await reader.readline()).decode().strip(), service.running)
        writer.close()
        await writer.wait_closed()


asyncio.run(main())
```

Callers in the same process can skip the relay: `async with service.use() as port`. Run the example
with `velopt demo reliability.on_demand_service`.

## Benchmark

```bash
velopt bench reliability.on_demand_service --quick
```

Both variants answer the same bursts of requests. `resident_pauses` out of `pauses` says how often
the service was still there when nobody used it. The time shows the price: a start for each burst.

## Time complexity

O(bytes) for passing on, plus one start of the service after each pause.

## Space complexity

At most 64 KiB per direction and connection, plus the buffers of the sockets. The service's own
memory is free during pauses.

## Trade-offs

- The first request after a pause waits for the start. If that is not acceptable, keep the service
  running, or choose a long `idle`.
- With requests that come a little less often than `idle`, the service is started again and again,
  which costs more than leaving it on.
- Every byte takes one more step through the relay. Large transfers cost CPU in this process.

## Limitations

- An open connection counts as work, also if nothing is sent. Clients that keep connections open
  keep the service alive; let them close idle ones.
- The free port is found before the service binds it. Another program can take it in between; then
  the start fails and the next request tries again.
- Only the process that was started is ended. A service with children of its own must end them when
  it is asked to; on Windows it is not asked but ended at once.
- If this process itself is killed, the service stays behind. Let a supervisor end both together.
- A request in flight while the service crashes is broken off, not repeated.
- Belongs to one event loop. Starting a process blocks the loop for a moment.
- `ServiceUnavailable` is raised by `use`; clients of the relay get `refusal`, an HTTP answer by
  default.

## Tests

`tests/reliability/on_demand_service` runs a real small server: many first requests with one start,
idling, a request during the stop, a start that hangs or fails, a crash, callers that give up, large
bodies, and `close` at the worst moments. After each test no process may be left.
