"""Choose a threshold from past inputs, then see what it does to new ones."""

from __future__ import annotations

from velopt.indexing.calibrated_gate import Gate, choose_threshold
from velopt.indexing.calibrated_gate.benchmark import make


def main() -> None:
    work = make(2_000)
    examples = [(max(given.scores), given.useful) for given in work.past]
    useful = [given for given in work.new if given.useful]
    print("promised misses   threshold   stage runs   useful ones missed")
    for rate in (0.01, 0.05, 0.10):
        chosen = choose_threshold(examples, miss_rate=rate)
        assert chosen is not None  # these examples allow every one of the rates
        gate = Gate(chosen)
        runs = sum(gate.passes(given.scores) for given in work.new)
        missed = sum(not gate.passes(given.scores) for given in useful)
        print(
            f"{rate:15.0%}   {chosen.threshold:9.3f}   {runs / len(work.new):10.0%}"
            f"   {missed / len(useful):18.1%}"
        )
    few = choose_threshold(examples[:20], miss_rate=0.01)
    print(f"with twenty examples: {few}, so the stage always runs: {Gate(few).passes([0.0])}")


if __name__ == "__main__":
    main()
