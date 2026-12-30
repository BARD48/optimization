"""The usual way without an array library: a dictionary of weights, stored as JSON."""

from __future__ import annotations

import json
from collections.abc import Iterable, Mapping


class DictLinear:
    """``score(features) = bias + sum(weight * value)``; decides yes if the score is above 0."""

    def __init__(self, weights: Mapping[str, float], bias: float = 0.0) -> None:
        self.weights = dict(weights)
        self.bias = bias

    def score(self, features: Mapping[str, float] | Iterable[str]) -> float:
        pairs = features.items() if isinstance(features, Mapping) else ((f, 1.0) for f in features)
        total = self.bias
        for feature, value in pairs:
            weight = self.weights.get(feature)
            if weight is not None:
                total += weight * value
        return total

    def decide(self, features: Mapping[str, float] | Iterable[str]) -> bool:
        return self.score(features) > 0

    def to_bytes(self) -> bytes:
        return json.dumps({"bias": self.bias, "weights": self.weights}).encode()

    @classmethod
    def from_bytes(cls, data: bytes) -> DictLinear:
        model = json.loads(data)
        return cls(model["weights"], model["bias"])
