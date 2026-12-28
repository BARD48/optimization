"""A child that is killed in its first attempt. The kill is simulated; no memory is used up."""

from __future__ import annotations

import sys
import tempfile
from pathlib import Path

from velopt.reliability.oom_victim import ExpendableLost, run_expendable, was_killed

CHILD = """
import os, pathlib, signal, sys
left = pathlib.Path(sys.argv[1])
kills = int(left.read_text())
if kills:
    left.write_text(str(kills - 1))
    if hasattr(signal, "SIGKILL"):
        os.kill(os.getpid(), signal.SIGKILL)
    os._exit(137)  # Windows has no signal 9; a shell would report it with this number
print(sum(range(1000)))
"""


def main() -> None:
    command = [sys.executable, "-I", "-S", "-c", CHILD]
    with tempfile.TemporaryDirectory() as folder:
        left = Path(folder) / "kills"

        def again(attempt: int) -> None:
            print(f"  attempt {attempt} was killed; memory may be free again now")

        for kills in (1, 2):
            left.write_text(str(kills))
            print(f"a child that is killed {kills} x, two attempts allowed:")
            try:
                done = run_expendable([*command, str(left)], attempts=2, before_retry=again)
                print(f"  result {done.stdout.decode().strip()}")
            except ExpendableLost as error:
                print(f"  given up: {error}")
    print(f"code -9 is a loss: {was_killed(-9)}; code 1 is the program's own: {was_killed(1)}")


if __name__ == "__main__":
    main()
