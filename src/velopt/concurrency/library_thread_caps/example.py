"""What four workers tell their libraries, and what happens if it is too late."""

from __future__ import annotations

import warnings

from velopt.concurrency.library_thread_caps import child_environment, thread_caps, usable_cores


def main() -> None:
    print(f"this process may use {usable_cores()} cores; the rest is an example with 16")
    shared = child_environment(4, cores=16, base={})
    print(f"for each of 4 children: {shared}")
    chosen = child_environment(4, cores=16, base={"OMP_NUM_THREADS": "7"})
    print(f"if the user has chosen:  {chosen}")

    environment: dict[str, str] = {}
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        with thread_caps(4, cores=16, environ=environment, libraries=("json", "warnings")) as caps:
            print(f"inside the block {len(environment)} variables are set to {caps.threads}")
    print(f"afterwards: {environment}")
    print(f"warning: {caught[0].message}")


if __name__ == "__main__":
    main()
