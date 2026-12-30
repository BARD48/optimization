"""Three readers of the telemetry of a shop, and what could go if nobody asks new questions."""

from __future__ import annotations

from experiments.measurement.unread_series import now_needed, unread_series

STORED = (
    "http_request_seconds_bucket",
    "http_request_seconds_sum",
    "http_request_seconds_count",
    "orders_total",
    "orders_created",
    "queue_length",
    "gc_pause_seconds_bucket",
    "gc_pause_seconds_sum",
    "gc_pause_seconds_count",
    "build_info",
)
READERS: dict[str, str | None] = {
    "dashboard": 'sum by (le) (rate(http_request_seconds_bucket{job="$job"}[$__rate_interval]))',
    "alerts": "expr: rate(orders_total[5m]) == 0\nsummary: no orders on {{ $labels.instance }}",
}


def main() -> None:
    report = unread_series(STORED, READERS)
    print("keep")
    for name, reason in report.keep.items():
        print(f"  {name:<30}{reason}")
    print("drop\n  " + "\n  ".join(report.drop))

    for label, text in (("a script", None), ("a template", "rate(${app}_requests_total[5m])")):
        careful = unread_series(STORED, READERS | {label: text})
        print(f"with one more reader: drop {len(careful.drop)}, because {careful.doubts[0]}")

    later = READERS | {"new dashboard": "max(queue_length)"}
    for name, reason in now_needed(report.drop, later).items():
        print(f"the drop list is out of date: {name} is {reason}")


if __name__ == "__main__":
    main()
