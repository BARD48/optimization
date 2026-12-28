"""A producer in a thread, a reader who loses the connection, and a producer that dies."""

from __future__ import annotations

import tempfile
import threading
import time
from pathlib import Path

from velopt.reliability.deterministic_run_log import ResumableLog


def main() -> None:
    now = [1_000.0]
    with (
        tempfile.TemporaryDirectory() as folder,
        ResumableLog(Path(folder) / "runs.db", clock=lambda: now[0]) as log,
    ):
        writer = log.start("answer", piece_chars=20)

        text = "The log keeps the answer while nobody is connected to it."

        def produce() -> None:
            with writer:
                for word in text.split():
                    writer.write(word + " ")
                    time.sleep(0.005)

        producer = threading.Thread(target=produce)
        producer.start()
        parts = log.follow("answer", poll=0.005)
        first = next(parts)
        parts.close()  # the connection is lost here
        print(f"read before the loss: {first.text!r}, position {first.position}")
        producer.join()
        rest = log.read("answer", first.position)
        print(f"read after it:        {rest.text!r}, {rest.state}")

        dead = log.start("second answer")
        dead.write("This one will never ")
        dead.beat()
        now[0] += 60  # a minute without a sign of life
        part = log.read("second answer")
        print(f"dead producer:        {part.text!r}, {part.state}")


if __name__ == "__main__":
    main()
