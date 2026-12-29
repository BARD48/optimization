"""Ask whether a new version differs from the old one more than the old one differs from itself.

A system with a model, a clock or a race in it does not give the same output twice. After a change
some outputs differ, but so do those of two runs of the old version, so neither "equal" nor
"different" can be said from one run each. Run each version at least twice on the same inputs, and
compare the disagreement across the versions with the disagreement inside of them.
"""

from __future__ import annotations

import math
import random
from collections.abc import Callable, Hashable, Mapping, Sequence
from dataclasses import dataclass
from itertools import combinations, product
from typing import Any

#: One run of one version: for every input, its observables by name.
Run = Mapping[Hashable, Mapping[str, Any]]
_ROUNDING = 1e-12


def same_value(a: object, b: object) -> float:
    """1.0 if equal, else 0.0."""
    return float(a == b)


def same_set(a: Sequence[Hashable], b: Sequence[Hashable]) -> float:
    """Shared items over all items (Jaccard). Two empty collections agree fully."""
    first, second = set(a), set(b)
    either = first | second
    return len(first & second) / len(either) if either else 1.0


def same_order(a: Sequence[object], b: Sequence[object]) -> float:
    """The share of places that hold the same item, of the longer one. Two empty ones agree."""
    longer = max(len(a), len(b))
    return sum(x == y for x, y in zip(a, b, strict=False)) / longer if longer else 1.0


def within(tolerance: float) -> Callable[[float | None, float | None], float]:
    """1.0 for numbers at most ``tolerance`` apart. ``None`` (no number) equals only itself."""
    if not 0 <= tolerance < math.inf:
        raise ValueError("tolerance must not be negative")

    def agreement(a: float | None, b: float | None) -> float:
        if a is None or b is None:
            return float(a is None and b is None)
        return float(a == b or abs(a - b) <= tolerance)

    return agreement


@dataclass(frozen=True)
class Observable:
    """Something in an output, how much two of them agree (0 to 1), and the accepted loss.

    ``margin`` is how much more disagreement than the system has with itself is still accepted.
    Choose it before the new version has been seen.
    """

    name: str
    agreement: Callable[[Any, Any], float]
    margin: float

    def __post_init__(self) -> None:
        if not 0 <= self.margin <= 1:
            raise ValueError("a margin lies between 0 and 1")


@dataclass(frozen=True)
class ObservableResult:
    """Mean disagreements (1 - agreement), and what the change adds to them.

    ``excess`` is across minus inside the old version, ``instability`` inside the new minus inside
    the old; each with the ends of its interval. ``worst`` are the inputs with the largest excess.
    """

    name: str
    within_old: float
    within_new: float
    across: float
    excess: float
    excess_low: float
    excess_high: float
    instability: float
    instability_low: float
    instability_high: float
    margin: float
    verdict: str
    worst: tuple[Hashable, ...]


@dataclass(frozen=True)
class Violation:
    rule: str
    version: str
    run: int
    input: Hashable


@dataclass(frozen=True)
class EquivalenceReport:
    """``verdict`` is ``pass``, ``fail`` or ``undecided``; ``reasons`` lists why it is not a pass.

    ``excluded`` counts inputs by the reason for leaving them out; ``excluded_only_new`` of them
    would have stayed if only the old version's runs had been looked at.
    """

    verdict: str
    reasons: tuple[str, ...]
    observables: Mapping[str, ObservableResult]
    violations: tuple[Violation, ...]
    inputs: int
    used: int
    excluded: Mapping[str, int]
    excluded_only_new: int


def _disagreement(observable: Observable, a: object, b: object) -> float:
    agreement = observable.agreement(a, b)
    if not 0 <= agreement <= 1:
        raise ValueError(f"{observable.name}: an agreement of {agreement!r} is not from 0 to 1")
    return 1 - agreement


def _mean(values: Sequence[float]) -> float:
    return math.fsum(values) / len(values)


def _interval(
    values: list[float], draws: list[list[int]], confidence: float
) -> tuple[float, float]:
    means = sorted(_mean([values[i] for i in draw]) for draw in draws)
    outside = int((1 - confidence) / 2 * len(means))
    return means[outside], means[-1 - outside]


def compare_versions(
    old: Sequence[Run],
    new: Sequence[Run],
    observables: Sequence[Observable],
    *,
    never: Mapping[str, Callable[[Hashable, Mapping[str, Any]], bool]] | None = None,
    exclude: Callable[[Hashable, Mapping[str, Any]], str | None] | None = None,
    min_inputs: int = 20,
    max_excluded: float = 0.1,
    confidence: float = 0.95,
    resamples: int = 2000,
    seed: int = 0,
) -> EquivalenceReport:
    """Compare two or more runs of each version on the same inputs.

    ``never`` are rules that no output may break; each returns ``True`` for a broken one. They are
    checked on every output of every run, also of excluded inputs. Any breach by the new version
    fails. ``exclude`` returns why an output cannot be compared (cut short, depends on an earlier
    answer), or ``None``; one such output leaves its input out, as does a run without the input.
    More than ``max_excluded`` of the inputs left out, or fewer than ``min_inputs`` left, gives
    ``undecided``. Intervals come from drawing inputs again (not pairs of runs, which share them).

    Raises ``ValueError`` for fewer than two runs of a version, no observables, an observable that
    an output does not have, or an agreement outside of 0 to 1.
    """
    if len(old) < 2 or len(new) < 2:
        raise ValueError("each version needs at least two runs")
    if not observables or len({o.name for o in observables}) != len(observables):
        raise ValueError("at least one observable, each with a name of its own")
    if min_inputs < 2 or not 0 <= max_excluded < 1 or not 0 < confidence < 1 or resamples < 100:
        raise ValueError("impossible options")
    inputs = list(dict.fromkeys(key for run in (*old, *new) for key in run))
    violations = tuple(
        Violation(rule, version, number, key)
        for version, runs in (("old", old), ("new", new))
        for number, run in enumerate(runs)
        for key, output in run.items()
        for rule, broken in (never or {}).items()
        if broken(key, output)
    )

    def why_not(key: Hashable, runs: Sequence[Run]) -> str | None:
        for run in runs:
            if key not in run:
                return "not in every run"
            reason = exclude(key, run[key]) if exclude else None
            if reason is not None:
                return reason
        return None

    used: list[Hashable] = []
    excluded: dict[str, int] = {}
    only_new = 0
    for key in inputs:
        of_old, of_new = why_not(key, old), why_not(key, new)
        reason = of_old or of_new
        if reason is None:
            used.append(key)
        else:
            excluded[reason] = excluded.get(reason, 0) + 1
            only_new += of_old is None

    reasons = [
        f"the new version broke '{rule}' {count} times"
        for rule in (never or {})
        if (count := sum(v.rule == rule and v.version == "new" for v in violations))
    ]
    failed = bool(reasons)
    gaps = []
    if len(used) < min_inputs:
        gaps.append(f"{len(used)} inputs to compare, {min_inputs} are needed")
    if inputs and (len(inputs) - len(used)) / len(inputs) > max_excluded:
        gaps.append(f"{len(inputs) - len(used)} of {len(inputs)} inputs were excluded")

    results: dict[str, ObservableResult] = {}
    if used:
        pick = random.Random(seed)
        draws = [pick.choices(range(len(used)), k=len(used)) for _ in range(resamples)]
    for observable in observables if used else ():
        name = observable.name
        inside_old, inside_new, across = [], [], []
        for key in used:
            try:
                first = [run[key][name] for run in old]
                second = [run[key][name] for run in new]
            except KeyError:
                raise ValueError(f"input {key!r} has an output without {name!r}") from None
            inside_old.append(
                _mean([_disagreement(observable, a, b) for a, b in combinations(first, 2)])
            )
            inside_new.append(
                _mean([_disagreement(observable, a, b) for a, b in combinations(second, 2)])
            )
            across.append(
                _mean([_disagreement(observable, a, b) for a, b in product(first, second)])
            )
        excess = [a - w for a, w in zip(across, inside_old, strict=True)]
        unstable = [n - w for n, w in zip(inside_new, inside_old, strict=True)]
        excess_low, excess_high = _interval(excess, draws, confidence)
        unstable_low, unstable_high = _interval(unstable, draws, confidence)
        verdict = "pass"
        if max(excess_high, unstable_high) > observable.margin + _ROUNDING:
            verdict = "undecided"
        if excess_low > observable.margin + _ROUNDING:
            verdict, failed = "fail", True
            reasons.append(f"{name}: differs from the old version more than that from itself")
        if unstable_low > observable.margin + _ROUNDING:
            verdict, failed = "fail", True
            reasons.append(f"{name}: the new version is less stable in itself")
        if verdict == "undecided":
            gaps.append(f"{name}: the interval reaches beyond the margin")
        order = sorted(range(len(used)), key=lambda i: -excess[i])
        results[name] = ObservableResult(
            name,
            _mean(inside_old),
            _mean(inside_new),
            _mean(across),
            _mean(excess),
            excess_low,
            excess_high,
            _mean(unstable),
            unstable_low,
            unstable_high,
            observable.margin,
            verdict,
            tuple(used[i] for i in order[:5] if excess[i] > 0),
        )
    # Too few or too selected inputs leave the observables open; a broken rule stays a breach.
    unfit = len(used) < min_inputs or any("excluded" in gap for gap in gaps)
    broken_rule = any(v.version == "new" for v in violations)
    verdict = "fail" if broken_rule or (failed and not unfit) else "undecided" if gaps else "pass"
    return EquivalenceReport(
        verdict,
        (*reasons, *gaps),
        results,
        violations,
        len(inputs),
        len(used),
        excluded,
        only_new,
    )
