"""Run well-behaved and hostile programs and see how each of them ends."""

from __future__ import annotations

import sys

from velopt.reliability.limited_child import run_limited

PROGRAMS = {
    "well-behaved": "print(6 * 7)",
    "bad input": "import sys; sys.exit('line 3 is not a number')",
    "endless loop": "while True: pass",
    "endless output": "while True: print('x' * 1000)",
    "memory hog": "parts = [bytearray(10 << 20) for _ in range(25)]",
    "curious": "import os; print('SECRET' in os.environ)",
}


def main() -> None:
    for name, program in PROGRAMS.items():
        hog = name == "memory hog"
        if hog and sys.platform == "darwin":
            continue  # macOS cannot limit memory
        result = run_limited(
            [sys.executable, "-I", "-S", "-c", program],
            seconds=0.3 if name == "endless loop" else 10,
            memory=120 * 1024 * 1024 if hog else None,
            max_output=10_000,
        )
        last_line = (result.stdout[:20] or result.stderr or b"-").decode().splitlines()[-1]
        print(f"{name:<15} {result.outcome:<16} {last_line}")
    print("the service is still here")


if __name__ == "__main__":
    main()
