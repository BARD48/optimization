"""The cheap solver gets stuck on the third item; the stronger one takes over from there."""

from __future__ import annotations

from velopt.concurrency.escalate_in_place import Escalator, StepReport

ITEMS = ["easy", "easy", "hard", "easy"]


def _solve(solver: str, solved: list[str]) -> StepReport:
    item = ITEMS[len(solved)]
    if item == "hard" and solver == "small":
        return StepReport(failed=True)
    solved.append(f"{item} by {solver}")
    return StepReport(done=len(solved) == len(ITEMS))


def main() -> None:
    solved: list[str] = []
    escalator: Escalator[str, list[str]] = Escalator(["small", "large"], after=2)
    result = escalator.run(_solve, solved)
    print(f"{result.reason}: {result.state}")
    print(f"option of each step: {list(result.used)}")


if __name__ == "__main__":
    main()
