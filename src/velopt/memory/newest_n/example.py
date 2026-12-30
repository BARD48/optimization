"""Keep the last three events of each device, although some arrive late."""

from __future__ import annotations

import random

from velopt.memory.newest_n import NewestN
from velopt.memory.newest_n.baseline import KeepAll


def main() -> None:
    pick = random.Random(1)
    events = [(f"device-{n % 4}", f"event {n}", n + pick.randrange(-6, 6)) for n in range(5000)]
    bounded: NewestN[str] = NewestN(3)
    complete = KeepAll(3)
    for key, event, at in events:
        bounded.add(key, event, at)
        complete.add(key, event, at)
    for device in sorted(map(str, bounded.keys())):
        same = bounded.newest(device) == complete.newest(device)
        print(device, bounded.newest(device), "same:", same)
    print("events held:", len(complete), "->", len(bounded))

    few: NewestN[str] = NewestN(limit=2, max_keys=2)
    for key in ("a", "b", "a", "c"):
        few.add(key, key.upper())
    print("with room for two keys:", few.keys(), "a:", few.newest("a"), "b:", few.newest("b"))


if __name__ == "__main__":
    main()
