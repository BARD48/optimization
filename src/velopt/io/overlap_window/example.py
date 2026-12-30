"""Two writers, one slower than the other: what a time alone misses."""

from __future__ import annotations

import json
from functools import partial

from velopt.io.overlap_window import OverlapCursor
from velopt.io.overlap_window.baseline import LastTimeCursor

# (id, time set by the writer), in the order in which they become visible
POLLS = [
    [("a", 10.0), ("b", 12.0)],
    [("a", 10.0), ("c", 11.0), ("b", 12.0)],  # c was dated before b and committed after it
    [("a", 10.0), ("c", 11.0), ("b", 12.0), ("d", 20.0)],
]


def _changed_since(rows: list[tuple[str, float]], since: float | None) -> list[tuple[str, float]]:
    return [r for r in rows if since is None or r[1] >= since]


def main() -> None:
    usual: list[str] = []
    last = LastTimeCursor()
    for visible in POLLS:
        last.poll(
            partial(_changed_since, visible),
            lambda key, time: usual.append(str(key)),
        )
    print("since the last time:", " ".join(usual))

    handled: list[str] = []
    cursor = OverlapCursor(overlap=5.0)
    for visible in POLLS:
        with cursor.window() as window:
            for key, time in visible:
                if (window.since is None or time >= window.since) and window.claim(key, time):
                    handled.append(key)
                    window.done(key, time)
        saved = json.dumps(cursor.state())
        cursor = OverlapCursor(overlap=5.0, state=json.loads(saved))  # as after a restart
    print("with an overlap:    ", " ".join(handled))
    print(f"next window starts at {cursor.since}, ids remembered: {len(cursor)}")


if __name__ == "__main__":
    main()
