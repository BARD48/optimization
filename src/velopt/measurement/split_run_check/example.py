"""A new folder that no pattern knows, a part that dies, and what the check says."""

from __future__ import annotations

from velopt.measurement.split_run_check import PartReport, baseline, check_split, plan_split


def main() -> None:
    tests = [f"tests/{folder}/test_a.py::test_{n}" for folder in ("api", "jobs") for n in range(3)]
    tests.append("tests/search/test_new.py::test_ranking")

    parts = baseline.split_by_patterns(tests, {"api": "tests/api/*", "jobs": "tests/jobs/*"})
    print(f"by patterns: {sum(map(len, parts.values()))} of {len(tests)} tests, both parts green")

    plan = plan_split(tests, parts=2, durations={tests[0]: 30.0, tests[1]: 2.0})
    for part in plan.parts:
        print(f"{part.name}: {len(part.items)} tests, about {part.seconds:.0f} s")
    first, second = plan.parts
    died = PartReport(second.number, second.items[:1], finished=False)
    for line in check_split(plan, [PartReport(first.number, first.items), died]).problems[:3]:
        print(f"  {line}")


if __name__ == "__main__":
    main()
