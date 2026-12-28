"""Watch a loop that works, then hangs."""

from __future__ import annotations

import tempfile
import time
from pathlib import Path

from velopt.reliability.heartbeat_file import BEAT_EVERY, MAX_AGE, beat, is_alive, shell_check


def main() -> None:
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "worker.beat"
        print(f"before the first round: alive={is_alive(path)}")
        for _ in range(3):
            beat(path)  # one line in each round of the loop
        print(f"while it works:         alive={is_alive(path)}")
        later = time.time() + MAX_AGE + 1
        print(f"silent for too long:    alive={is_alive(path, clock=lambda: later)}")
    print(f"beat every {BEAT_EVERY:g} s, give up after {MAX_AGE:g} s")
    print("as a health check command:")
    print(f"  {shell_check('/tmp/worker.beat')}")


if __name__ == "__main__":
    main()
