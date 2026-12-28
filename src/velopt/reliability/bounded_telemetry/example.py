"""A collector that hangs: the service goes on, and stops in time."""

from __future__ import annotations

import threading
import time

from velopt.reliability.bounded_telemetry import TelemetryBuffer


def main() -> None:
    received: list[int] = []
    with TelemetryBuffer(received.extend, capacity=100, batch=10) as healthy:
        for number in range(25):
            healthy.add(number)
    print(f"healthy collector: sent {healthy.sent}, in order: {received == list(range(25))}")

    answer = threading.Event()  # never comes while the service runs
    hanging: TelemetryBuffer[int] = TelemetryBuffer(
        lambda items: answer.wait(), capacity=100, batch=10
    )
    for number in range(1000):
        hanging.add(number)
    print(f"hanging collector: at most 100 wait: {hanging.waiting <= 100}")
    start = time.monotonic()
    complete = hanging.close(timeout=0.1)
    print(f"closed in time: {time.monotonic() - start < 1}, everything delivered: {complete}")
    print(f"items dropped and counted: {hanging.dropped >= 980}")
    answer.set()


if __name__ == "__main__":
    main()
