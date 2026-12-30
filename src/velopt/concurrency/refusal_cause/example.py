"""Four calls that worked together, then refusals with fewer and with more calls."""

from __future__ import annotations

from contextlib import ExitStack
from typing import Literal

from velopt.concurrency.refusal_cause import RefusalJudge


def main() -> None:
    now = 0.0
    judge = RefusalJudge(remember=600, clock=lambda: now)
    with ExitStack() as calls:
        for call in [calls.enter_context(judge.watch()) for _ in range(4)]:
            call.answered()
    print(f"proven to work together: {judge.proven}")

    def refusal_with(others: int, stated: Literal["parallel", "rate"] | None = None) -> str:
        with ExitStack() as calls:
            for _ in range(others):
                calls.enter_context(judge.watch())
            return calls.enter_context(judge.watch()).refused(stated=stated)

    print(f"refused with 3 calls under way: {refusal_with(2)} -> wait, keep the slots")
    print(f"refused with 5 calls under way: {refusal_with(4)} -> take slots away")
    now = 700.0
    print(f"ten minutes later nothing is proven any more: {refusal_with(2)}")
    print(f"the service says it itself: {refusal_with(9, 'rate')}")


if __name__ == "__main__":
    main()
