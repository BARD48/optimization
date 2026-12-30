# Join tiny writes

`io.coalesced_writes`

## Problem

Output that is produced in crumbs (words, log lines, small frames) is sent crumb by crumb. Each
one costs a system call, often a packet with its headers, and a wake-up of the receiver.

## When to use it

- An async program writes many pieces of a few bytes to a socket, a pipe or a file.
- A delay of a few milliseconds does not matter to the reader.

## Approach

Collect what is written. Send when enough has come together, or when the oldest byte has waited
long enough, whichever is first.

## Baseline implementation

[baseline.py](baseline.py) calls `send` for every write.

## Optimized implementation

[optimized.py](optimized.py), `WriteCoalescer`:

1. `write` appends to a buffer. The first byte in an empty buffer starts a timer of `max_delay`.
2. `max_bytes` waiting bytes, the timer or `flush()` start the sending. Only one send runs at a
   time, so the order is kept; what arrives meanwhile goes out right after it.
3. Once `max_bytes` wait, `write` itself waits for the sending. A slow receiver slows the writer.
4. Leaving `async with` sends the rest, also when the block ends with an error. A cancelled block
   gives up instead: a receiver that hangs must not hold up a timeout.
5. If `send` fails, the writer stops for good and reports the error in the next call, at the
   latest on closing.

## Usage

```python
import asyncio

from velopt.io import WriteCoalescer


async def main():
    sent = []

    async def send(data: bytes) -> None:  # e.g. writer.write(data); await writer.drain()
        sent.append(data)

    async with WriteCoalescer(send, max_bytes=4096, max_delay=0.005) as out:
        for word in ("many", "small", "words"):
            await out.write(word.encode() + b" ")
    print(sent)


asyncio.run(main())
```

| Argument | Meaning |
|---|---|
| `send` | async function that takes `bytes` |
| `max_bytes` | start sending when so many bytes wait |
| `max_delay` | longest time in seconds a byte waits for company |

## Benchmark

```bash
velopt bench io.coalesced_writes --quick
```

Words travel one by one over a local socket. The received bytes must be equal; the number of sends
is reported.

## Time complexity

O(total bytes). The number of sends is at most the number of writes, and about
total bytes / `max_bytes` when the writer is fast.

## Space complexity

About `max_bytes` waiting and as many on their way, plus one write per task that writes.

## Trade-offs

- Up to `max_delay` is added to the arrival of a lonely write. Call `flush()` after something the
  other side is waiting for.
- For writes that are already large it only adds a copy.
- Some layers below collect too (`TCP` with Nagle's algorithm, buffered files). Joining above them
  still saves the calls.

## Limitations

- `max_bytes` starts a send; it does not cut one. A piece can be larger.
- The delay counts until `send` is called. While a send runs, new bytes wait for its end.
- After an error of `send`, that error is raised by every later call; how much of the failed piece
  arrived is unknown. `RuntimeError` after closing.
- Cancelling `write` or `flush` ends the wait, not the sending, so no piece is torn. Cancelling
  the whole `async with` block, or `aclose()`, ends the sending too; what still waited is lost.
- For the tasks of one event loop. It is not safe for threads.

## Tests

`tests/io/coalesced_writes` covers equal bytes for random crumbs, both triggers, flush, closing
after errors, failing and slow sends, cancellation, and that no task or timer is left.
