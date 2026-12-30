"""A receiver counts more than we think. The request is cut twice, the next one only once."""

from __future__ import annotations

import math

from velopt.serialization.shrink_on_refusal import (
    Passage,
    SizeRatio,
    SizeRefused,
    send_shrinking,
)

LIMIT = 200


def receive(texts: list[str]) -> str:
    """Counts one unit for every three characters. The sender believes it is four."""
    units = sum(len(text) for text in texts) / 3
    print(f"  received {units:5.1f} units: {'refused' if units > LIMIT else 'accepted'}")
    if units > LIMIT:
        raise SizeRefused(f"{units} units")
    return "done"


def main() -> None:
    ratio = SizeRatio()
    passages = [
        Passage("Summarise the text and mention the appendix.", math.inf),
        Passage("text " * 110, value=2),
        Passage("appendix " * 20, value=1),
    ]
    for title in ("first request", "second request, with what the first one taught"):
        print(f"{title}: we expect {sum(len(p.text) for p in passages) / 4:.1f} units")
        result = send_shrinking(
            receive, passages, limit=LIMIT, measure=lambda text: len(text) / 4, ratio=ratio
        )
        print(f"  {result.attempts} attempts, {result.left_out} characters left out")


if __name__ == "__main__":
    main()
