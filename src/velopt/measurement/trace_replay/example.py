"""The same cache under a shuffled handful of requests and under a trace with real variety."""

from __future__ import annotations

import asyncio

from velopt.measurement.trace_replay import generate_trace, key_space, replay_trace
from velopt.measurement.trace_replay.baseline import send_shuffled
from velopt.measurement.trace_replay.benchmark import Cache


async def compare() -> None:
    trace = generate_trace(
        2_000, keys=1_200, identities=300, rate=0.5, skew=0.8, locality=0.3, seed=5
    )
    wanted = key_space(trace)
    print(
        f"wanted: {wanted.keys} keys, {wanted.identities} people, {wanted.repeat_share:.0%} "
        f"repeats, half of them within {wanted.repeat_distance:.0f} requests"
    )
    usual = Cache()
    await send_shuffled(trace, usual.send)
    print(f"50 requests, shuffled: {usual.hits / usual.requests:.0%} answered by the cache")
    real = Cache()
    report = await replay_trace(trace, real.send, clock=real.clock, sleep=real.sleep)
    print(f"the trace replayed:    {real.hits / real.requests:.0%} answered by the cache")
    print(f"sent as wanted: {report.space == wanted}, {report.seconds / 60:.0f} minutes of traffic")


def main() -> None:
    asyncio.run(compare())


if __name__ == "__main__":
    main()
