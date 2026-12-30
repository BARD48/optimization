"""Five results that a build could hand to its gate."""

from __future__ import annotations

from velopt.measurement.fail_closed_gate import MetricLimit, decide
from velopt.measurement.fail_closed_gate.baseline import exit_code
from velopt.measurement.fail_closed_gate.optimized import Figures


def main() -> None:
    limits = {"latency": MetricLimit(most=1.05), "recall": MetricLimit(least=0.98)}
    reference: Figures = {"latency": [10, 11, 10, 12, 10], "recall": [0.9] * 5}
    good: Figures = {"latency": [9, 10, 9, 11, 9], "recall": [0.9] * 5}
    results: dict[str, Figures | None] = {
        "all is well": good,
        "slower": {**good, "latency": [14, 15, 14, 16, 14]},
        "the candidate crashed": None,
        "a metric was renamed": {"latency_ms": good["latency"], "recall": good["recall"]},
        "not a number": {**good, "recall": [float("nan")] * 5},
    }
    for title, candidate in results.items():
        decision = decide(reference, candidate, limits)
        usual = exit_code(reference, candidate, limits)
        print(f"{title}: {decision.verdict} (exit {decision.exit_code}; usual gate: exit {usual})")
        for reason in decision.reasons:
            print("  ", reason)


if __name__ == "__main__":
    main()
