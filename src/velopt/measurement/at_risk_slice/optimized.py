"""Judge the cases that a cut in capacity endangers, with a gate of their own.

A smaller pool, a dropped component or a lower limit harms one kind of case and leaves the others
alone, so the average over the whole test set hides it. The reference run knows which cases are at
risk: those whose right answer only the dropped component found, or that came from the part of the
pool that is cut off. They form a slice, fixed before the candidate is seen, and the slice has to
be non-inferior by the same rule as the whole set.
"""

from __future__ import annotations

import hashlib
import json
import math
from collections.abc import Callable, Hashable, Mapping
from dataclasses import dataclass
from statistics import NormalDist
from typing import Any

WHOLE = "all cases"
_CORRECTIONS = ("holm", "bonferroni", "none")


@dataclass(frozen=True)
class ReferenceCase:
    """What the reference run did with one case.

    ``score`` from 0 to 1 (hit or miss, recall). ``found_by`` names the components that found the
    right answer, ``position`` its place in the pool, from 1. ``None`` means not recorded.
    """

    score: float
    found_by: frozenset[str] | None = None
    position: int | None = None


#: Whether a case belongs to a slice; ``None`` if the record does not say.
Rule = Callable[[ReferenceCase], bool | None]


def only_found_by(component: str) -> Rule:
    """Right answers that no other component found. A case without any score is not at risk."""

    def rule(case: ReferenceCase) -> bool | None:
        if case.score == 0:
            return False
        return None if case.found_by is None else case.found_by == {component}

    return rule


def found_beyond(position: int) -> Rule:
    """Right answers that stood deeper in the pool than the new size of the pool."""

    def rule(case: ReferenceCase) -> bool | None:
        if case.score == 0:
            return False
        return None if case.position is None else case.position > position

    return rule


@dataclass(frozen=True)
class GroupResult:
    """``difference`` is candidate minus baseline; ``low`` and ``high`` are one-sided bounds."""

    name: str
    cases: int
    difference: float | None
    low: float | None
    high: float | None
    p: float | None
    verdict: str
    reason: str = ""


@dataclass(frozen=True)
class SliceDecision:
    """``verdict``: ``pass`` if every group passed, ``fail`` if one did, else ``undecided``."""

    verdict: str
    whole: GroupResult
    slices: Mapping[str, GroupResult]
    digest: str

    @property
    def exit_code(self) -> int:
        """0 pass, 1 fail, 3 undecided."""
        return {"pass": 0, "fail": 1}.get(self.verdict, 3)


@dataclass(frozen=True)
class SlicePlan:
    """The cases, the slices and the rule, fixed before a candidate exists.

    Made by :func:`plan_gate`. Store ``digest`` before the candidate is run.
    """

    baseline: Mapping[Any, float]
    members: Mapping[str, tuple[Hashable, ...]]
    unlabelled: Mapping[str, int]
    margin: float
    min_cases: int
    confidence: float
    correction: str
    digest: str

    def judge(self, candidate: Mapping[Any, float]) -> SliceDecision:
        """Compare the candidate's scores, case by case, with the baseline's.

        A group with a case that the candidate has no score for is ``undecided``. Raises
        ``ValueError`` for a score that is not from 0 to 1.
        """
        for score in candidate.values():
            if not 0 <= score <= 1:
                raise ValueError("scores lie between 0 and 1")
        whole = self._group(WHOLE, tuple(self.baseline), candidate, 0, 1 - self.confidence)
        names = list(self.members)
        groups = {
            name: self._group(
                name, self.members[name], candidate, self.unlabelled[name], 1 - self.confidence
            )
            for name in names
        }
        self._correct(groups, candidate)
        verdicts = [whole.verdict, *(group.verdict for group in groups.values())]
        verdict = (
            "fail" if "fail" in verdicts else "pass" if set(verdicts) == {"pass"} else "undecided"
        )
        return SliceDecision(verdict, whole, groups, self.digest)

    def _group(
        self,
        name: str,
        cases: tuple[Hashable, ...],
        candidate: Mapping[Any, float],
        unlabelled: int,
        level: float,
    ) -> GroupResult:
        def open_(reason: str) -> GroupResult:
            return GroupResult(name, len(cases), None, None, None, None, "undecided", reason)

        if unlabelled:
            return open_(f"{unlabelled} cases are not labelled, so who belongs is not known")
        missing = sum(case not in candidate for case in cases)
        if missing:
            return open_(f"the candidate has no score for {missing} cases")
        if len(cases) < self.min_cases:
            return open_(f"{len(cases)} cases, {self.min_cases} are needed")
        differences = [candidate[case] - self.baseline[case] for case in cases]
        # One made-up gain and one made-up loss: a spread of zero in a small sample is not
        # certainty (the adjustment of Agresti and Caffo for paired proportions).
        padded = [*differences, 1.0, -1.0]
        count = len(padded)
        mean = math.fsum(padded) / count
        variance = math.fsum((d - mean) ** 2 for d in padded) / (count - 1)
        error = math.sqrt(variance / count)
        normal = NormalDist()
        reach = normal.inv_cdf(1 - level) * error
        low, high = mean - reach, mean + reach
        p = 1 - normal.cdf((mean + self.margin) / error)
        verdict = "pass" if p < level else "fail" if high < -self.margin else "undecided"
        plain = math.fsum(differences) / len(differences)
        return GroupResult(name, len(cases), plain, low, high, p, verdict)

    def _correct(self, groups: dict[str, GroupResult], candidate: Mapping[Any, float]) -> None:
        """Ask more of each slice when there are several. Only ``pass`` is made harder."""
        asked = [name for name, group in groups.items() if group.p is not None]
        if self.correction == "none" or len(asked) < 2:
            return
        alpha = 1 - self.confidence
        asked.sort(key=lambda name: groups[name].p or 0.0)
        stopped = False
        for rank, name in enumerate(asked):
            group = groups[name]
            holm = self.correction == "holm"
            held = not (group.p or 0.0) < alpha / (len(asked) - rank if holm else len(asked))
            # Holm: after the first slice that does not get through, none does.
            stopped = held = held or (holm and stopped)
            if held and group.verdict == "pass":
                groups[name] = GroupResult(
                    name,
                    group.cases,
                    group.difference,
                    group.low,
                    group.high,
                    group.p,
                    "undecided",
                    f"not clear enough for one of {len(asked)} slices",
                )


def plan_gate(
    reference: Mapping[Any, ReferenceCase],
    slices: Mapping[str, Rule],
    *,
    margin: float,
    baseline_scores: Mapping[Any, float] | None = None,
    min_cases: int = 30,
    confidence: float = 0.95,
    correction: str = "holm",
) -> SlicePlan:
    """Fix slices and rule from the reference run alone.

    ``margin`` is the loss of mean score that is still accepted, for the whole set and every slice
    alike. ``baseline_scores`` are what the candidate is compared with; give those of a **second**
    reference run if the reference does not repeat itself, otherwise the cases that were chosen for
    having succeeded seem to get worse by themselves. ``correction`` is ``holm``, ``bonferroni``
    (the level divided by the number of slices) or ``none``.

    Raises ``ValueError`` for impossible options, scores outside 0 to 1, a slice named
    ``all cases``, or baseline scores that lack a case. A pure function; the plan does not change.
    """
    if not 0 <= margin < 1 or not 0.5 < confidence < 1 or min_cases < 2:
        raise ValueError("margin from 0 to 1, confidence above 0.5, min_cases at least 2")
    if correction not in _CORRECTIONS:
        raise ValueError(f"correction must be one of {', '.join(_CORRECTIONS)}")
    if not reference or WHOLE in slices:
        raise ValueError(f"a reference run is needed, and no slice may be called {WHOLE!r}")
    if baseline_scores is None:
        scores = {case: record.score for case, record in reference.items()}
    else:
        if not set(reference) <= set(baseline_scores):
            raise ValueError("the baseline scores lack cases of the reference run")
        scores = {case: baseline_scores[case] for case in reference}
    if not all(
        0 <= value <= 1 for value in (*scores.values(), *(r.score for r in reference.values()))
    ):
        raise ValueError("scores lie between 0 and 1")
    members: dict[str, tuple[Hashable, ...]] = {}
    unlabelled: dict[str, int] = {}
    for name, rule in slices.items():
        answers = {case: rule(record) for case, record in reference.items()}
        members[name] = tuple(case for case, answer in answers.items() if answer)
        unlabelled[name] = sum(answer is None for answer in answers.values())
    fixed = [
        sorted((repr(case), value) for case, value in scores.items()),
        sorted(
            (name, sorted(map(repr, cases)), unlabelled[name]) for name, cases in members.items()
        ),
        [margin, min_cases, confidence, correction],
    ]
    digest = hashlib.sha256(json.dumps(fixed).encode()).hexdigest()
    return SlicePlan(scores, members, unlabelled, margin, min_cases, confidence, correction, digest)
