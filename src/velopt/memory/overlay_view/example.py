"""One call with a longer time limit than everybody else."""

from __future__ import annotations

import sys
from typing import Any

from velopt.memory.overlay_view import Overlay, baseline


def main() -> None:
    settings: dict[str, Any] = {
        "http": {"timeout": 10, "retries": 3, "agent": "example"},
        "limits": {f"limit {number}": number for number in range(2_000)},
        **{f"option {number}": number for number in range(2_000)},
    }
    override = {"http": {"timeout": 60}, "limits": {"limit 7": 0}}
    copy = baseline.merged(settings, override, nested=True)
    view = Overlay(settings, override, nested=True)
    copied = sys.getsizeof(copy) + sys.getsizeof(copy["limits"]) + sys.getsizeof(copy["http"])
    print(f"copy: {copied:,} bytes of tables for this call")
    print(f"view: {sys.getsizeof(view):,} bytes, equal to the copy: {view == copy}")
    print(f"http: {dict(view['http'])}")
    print(f"everybody else still has timeout {settings['http']['timeout']}")
    try:
        view["http"]["timeout"] = 5
    except TypeError as error:
        print(f"writing: {error}")
    settings["http"]["retries"] = 4
    print(f"a later change of the settings is visible: retries {view['http']['retries']}")


if __name__ == "__main__":
    main()
