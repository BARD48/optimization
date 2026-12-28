"""A group that looks uniform, until it changes."""

from __future__ import annotations

import random

from velopt.concurrency.group_verdict import GroupVerdict


def main() -> None:
    looked_at = 0

    def judge(number: int) -> str:  # stands for something slow
        nonlocal looked_at
        looked_at += 1
        return "keep" if number < 600 else "drop"

    group: GroupVerdict[int, str] = GroupVerdict(recheck=0.1, pick=random.Random(4).random)
    for number in range(1000):
        before = group.withdrawn
        verdict = group.decide(number, judge)
        if number in (0, 500) or group.withdrawn != before:
            source = "judged" if verdict.judged else "inherited"
            print(f"member {number}: {verdict.value}, {source}: {verdict.reason}")
            print(f"    the judge has looked at {looked_at} of {number + 1} members")
        if group.withdrawn != before:
            print("    the verdict of the group is withdrawn")
    print(f"{len(group.inherited)} members had inherited it and should be judged now")


if __name__ == "__main__":
    main()
