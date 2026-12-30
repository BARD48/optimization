"""Drop one of two retrievers from a made-up search. The average passes; the slice does not."""

from __future__ import annotations

from velopt.measurement.at_risk_slice import baseline, only_found_by, plan_gate
from velopt.measurement.at_risk_slice.benchmark import simulate


def main() -> None:
    reference, candidate = simulate(2000, only_words=0.04, seed=1)
    scores = {case: record.score for case, record in reference.items()}
    print(f"the average says: {baseline.average_passes(scores, candidate, margin=0.05)}")
    plan = plan_gate(reference, {"only words": only_found_by("words")}, margin=0.05)
    print(f"plan fixed before the candidate: {plan.digest[:12]}")
    decision = plan.judge(candidate)
    for group in (decision.whole, *decision.slices.values()):
        print(
            f"  {group.name:10} {group.cases:5} cases  difference {group.difference:+.3f}"
            f"  {group.verdict}"
        )
    print(f"the gate says: {decision.verdict}")


if __name__ == "__main__":
    main()
