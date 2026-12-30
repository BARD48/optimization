"""Read the words of a recognition answer, and compare the memory it takes."""

from __future__ import annotations

import json
import tracemalloc
from collections.abc import Callable
from typing import Any

from velopt.serialization.shrink_while_parsing import Kind, baseline, loads_shrunk

KINDS = [
    Kind(lambda word: word["text"], keys={"text", "box", "confidence"}),
    Kind(lambda page: page["words"], keys={"words", "full_text"}),
]


def _peak(load: Callable[..., Any], text: str) -> tuple[Any, int]:
    tracemalloc.start()
    try:
        result = load(text, KINDS)
        return result, tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()


def main() -> None:
    texts = [f"word{n % 90}" for n in range(5000)]
    words = [
        {"text": text, "box": [n * 0.5, 1.5, n * 0.5 + 4, 9.5], "confidence": 0.98}
        for n, text in enumerate(texts)
    ]
    text = json.dumps({"words": words, "full_text": " ".join(texts)})
    full, full_peak = _peak(baseline.loads_shrunk, text)
    small, small_peak = _peak(loads_shrunk, text)
    print(f"{len(small)} words, the same both ways: {small == full}")
    print(f"text {len(text)} characters")
    print(f"decode, then shrink: peak {full_peak} bytes")
    print(f"shrink while parsing: peak {small_peak} bytes")


if __name__ == "__main__":
    main()
