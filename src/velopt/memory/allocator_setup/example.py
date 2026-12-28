"""Show what a child would be started with, and run one where the settings have an effect."""

from __future__ import annotations

import os
import subprocess
import sys

from velopt.memory.allocator_setup import UnsupportedAllocator, allocator_environment, supported

CHILD = "import os; print('child:', os.environ.get('MALLOC_MMAP_THRESHOLD_', 'not set'))"


def main() -> None:
    print("supported here:", supported())
    try:
        environment = allocator_environment(256 * 1024)
    except UnsupportedAllocator as reason:
        print("not used:", reason)
        environment = dict(os.environ)
    print("this process:", os.environ.get("MALLOC_MMAP_THRESHOLD_", "not set"))
    done = subprocess.run(
        [sys.executable, "-I", "-S", "-c", CHILD],
        env=environment,
        capture_output=True,
        text=True,
        timeout=30,
        check=True,
    )
    print(done.stdout.strip())


if __name__ == "__main__":
    main()
