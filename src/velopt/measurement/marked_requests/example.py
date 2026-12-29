"""A drill in which the totals agree and the marks do not."""

from __future__ import annotations

from velopt.measurement.marked_requests import mark_changes_key
from velopt.measurement.marked_requests.baseline import totals_agree
from velopt.measurement.marked_requests.benchmark import optimized_report


def main() -> None:
    report = optimized_report(100, after_effect=True, early_answer=True)
    calls = sum(n * requests for n, requests in report.distribution["model"].items())
    print(f"totals agree: {totals_agree(report.told['accepted'], calls, calls)}")
    print(f"calls of the model for each request: {report.distribution['model']}")
    print(f"lost {len(report.marks('lost'))}, doubled {len(report.marks('doubled'))}")
    print("with deduplication:", optimized_report(100, after_effect=True, deduplicate=True).clean)

    question = "what is the term?"
    print(
        "a mark in the question changes the cache key:",
        mark_changes_key(lambda mark: f"{question} {mark}"),
    )
    print("a mark in a note beside it does not:", not mark_changes_key(lambda mark: question))


if __name__ == "__main__":
    main()
