"""A tiny mood classifier: build it, store it, load it, use it."""

from __future__ import annotations

from itertools import pairwise

from velopt.indexing.sparse_model import SparseLinear, SparseModelError
from velopt.indexing.sparse_model.baseline import DictLinear

WEIGHTS = {"good": 1.5, "great": 2.0, "bad": -1.75, "awful": -2.5, "not good": -3.0}


def features(text: str) -> list[str]:
    words = text.lower().split()
    return words + [" ".join(pair) for pair in pairwise(words)]


def main() -> None:
    model = SparseLinear.from_weights(WEIGHTS, bias=-0.1)
    plain = DictLinear(WEIGHTS, bias=-0.1)
    stored = model.to_bytes()
    loaded = SparseLinear.from_bytes(stored)
    print(f"{len(model)} weights: {len(stored)} bytes, as JSON {len(plain.to_bytes())}")
    for text in ("A great day", "This is not good", "Nothing special"):
        score = loaded.score(features(text))
        answer = "good" if loaded.decide(features(text)) else "bad"
        print(f"{score:+.2f} {answer:<4} same={score == plain.score(features(text))}  {text}")
    try:
        SparseLinear.from_bytes(stored[:-10])
    except SparseModelError as error:
        print(f"cut off: {error}")


if __name__ == "__main__":
    main()
