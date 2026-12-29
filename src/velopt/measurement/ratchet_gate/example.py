"""A small made-up code base: moving a query is fine, a new one is not, a fix lowers the bar."""

from __future__ import annotations

import tempfile
from collections.abc import Callable
from datetime import date
from pathlib import Path

from velopt.measurement.ratchet_gate import Tally, check_ratchet, line_counter, update_ratchet


def queries(code: dict[str, str]) -> dict[str, Callable[[], Tally]]:
    return {"query in a loop": line_counter(code.items, r"\.fetch_one\(", sample="db.fetch_one(q)")}


def main() -> None:
    today = date(2026, 1, 1)
    code = {"orders.py": "a = db.fetch_one(first)\nb = db.fetch_one(second)\n", "other.py": ""}
    with tempfile.TemporaryDirectory() as folder:
        baseline = Path(folder) / "ratchet.json"
        update_ratchet(queries(code), baseline, today=today)
        first, second = "a = db.fetch_one(first)\n", "b = db.fetch_one(second)\n"
        third = "c = db.fetch_one(third)\n"
        changes = {
            "one query moved": {"orders.py": first, "other.py": "    " + second},
            "one swapped for another": {"orders.py": first + third, "other.py": ""},
            "one removed": {"orders.py": first, "other.py": ""},
            "files not found": {},
        }
        for label, changed in changes.items():
            report = check_ratchet(queries(changed), baseline, today=today)
            print(f"{label:24} exit {report.exit_code}", end="")
            print("".join(f"  new: {item.text}" for item in report.new), end="")
            print(
                "".join(f"  lower the baseline: {a} -> {b}" for a, b in report.fallen.values()),
                end="",
            )
            print("".join(f"  {problem}" for problem in report.problems))


if __name__ == "__main__":
    main()
