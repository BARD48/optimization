"""One JSON value after a paragraph of prose: every slice, or one decoding."""

from __future__ import annotations

import json

from velopt.bench import Suite, Variant
from velopt.bench.data import records, text
from velopt.serialization.first_json_value import baseline, optimized


def _answers(count: int, rows: int) -> list[str]:
    """Answers with a few brackets in the prose and rows whose strings hold brackets."""
    answers = []
    for number in range(count):
        data = [
            {**row, "note": f"[{n}] {row['note']} }}"}
            for n, row in enumerate(records(rows, number))
        ]
        body = json.dumps({"rows": data, "count": rows}, ensure_ascii=False, indent=1)
        before = f"{text(60, number)} See {{name}} and [the list].\n```json\n"
        answers.append(f"{before}{body}\n```\n{text(20, number + 1)} [end]")
    return answers


SUITE = Suite(
    technique="serialization.first_json_value",
    variants=(
        Variant("every slice", lambda texts: [baseline.first_json_value(t) for t in texts]),
        Variant("one decoding", lambda texts: [optimized.first_json_value(t) for t in texts]),
    ),
    datasets={
        "small": lambda: _answers(5, 10),
        "medium": lambda: _answers(5, 50),
        "large": lambda: _answers(4, 150),
    },
    notes="the values are complete; for a truncated one the two ways disagree on purpose",
)
