"""A search with changing terms finds less and less, and then the same things again."""

from __future__ import annotations

from velopt.concurrency.no_progress_stop import NextStep, NoveltyGate

ROUNDS = [
    ["The limit is 3.5 kg.", "Return within 14 days"],
    ["return within 14 days!", "The limit is 35 kg."],
    ["THE LIMIT IS 35 KG", "the limit is 3.5 kg"],
    ["Return  within  14 days"],
    ["A shop in the old town"],
    ["the limit is 3.5 kg"],
    ["a shop, in the old town"],
    ["never asked for"],
]


def main() -> None:
    gate: NoveltyGate[str] = NoveltyGate(patience=2, changes=1)
    for results in ROUNDS:
        report = gate.round(results)
        print(f"round {gate.rounds}: {report.new} new, {report.known} known -> ", end="")
        print(f"{report.step.value} ({report.reason})")
        if report.step is NextStep.STOP:
            break


if __name__ == "__main__":
    main()
