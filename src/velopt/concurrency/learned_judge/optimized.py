"""Learn the cheap judge that does not exist from the log of the expensive one.

A costly judge, a person or a large model, decides every case, and its past verdicts lie in a log.
Here a very small classifier (hashed words, logistic regression) is trained on that log. On
verdicts that it did not see, borders for "sure yes" and "sure no" are chosen so that the error
rate is kept with a one-sided confidence bound. It first runs in shadow, then decides only the
cases beyond the borders, keeps sending a share of them to the expensive judge, and stops when the
disagreement grows.
"""

from __future__ import annotations

import math
import random
import re
import zlib
from collections import Counter, deque
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass
from hashlib import blake2b
from typing import Literal

_WORD = re.compile(r"\w+")
_DIGITS = re.compile(r"\d+")


@dataclass(frozen=True)
class Case:
    """What is judged. ``group`` is where it comes from, such as a source or a form.

    ``key`` names copies and near-copies, so that training and held-out verdicts share none. By
    default it is made of the set of words, without case, order and the values of numbers.
    """

    text: str
    group: str
    key: str | None = None


@dataclass(frozen=True)
class Judgement:
    """``probability`` is the classifier's opinion of "yes", ``None`` if there is no model."""

    yes: bool
    by: Literal["learned", "expensive"]
    version: str
    probability: float | None = None


@dataclass(frozen=True)
class Borders:
    """What one training allows. A border of ``None`` means: never decide this class."""

    yes_above: float | None
    no_below: float | None
    #: Verdicts used to fit, and verdicts used to choose the borders.
    training: int
    held_out: int
    #: The groups with enough training examples.
    groups: frozenset[str]


@dataclass
class LearnedCounts:
    """``checked`` and ``disagreed`` count decisions of the live judge that were sent to the
    expensive one; the ``shadow`` ones what it would have decided before it was live."""

    learned: int = 0
    expensive: int = 0
    checked: int = 0
    disagreed: int = 0
    shadow_confident: int = 0
    shadow_disagreed: int = 0


@dataclass(frozen=True)
class _Logged:
    features: tuple[int, ...]
    key: str
    group: str
    yes: bool
    uniform: bool  # sent to the expensive judge at the same rate as every other case then


@dataclass(frozen=True)
class _Model:
    weights: dict[int, float]
    bias: float
    borders: Borders
    limits: dict[bool, float]  # the error rate that each class was allowed


def _below(errors: int, cases: int, rate: float) -> float:
    """P(X <= errors) for X binomial(cases, rate), with 0 < rate < 1."""
    log_yes, log_no = math.log(rate), math.log1p(-rate)
    head = math.lgamma(cases + 1)
    return math.fsum(
        math.exp(
            head
            - math.lgamma(i + 1)
            - math.lgamma(cases - i + 1)
            + i * log_yes
            + (cases - i) * log_no
        )
        for i in range(min(errors, cases) + 1)
    )


class LearnedJudge:
    """``await judge.judge(case)`` returns a :class:`Judgement`.

    ``expensive(case)`` decides yes or no. Feed the old log with :meth:`add`, call :meth:`train`,
    watch ``counts.shadow_*``, then :meth:`go_live`.

    A class (yes or no) is decided only if on held-out verdicts the upper ``confidence`` bound of
    its error rate is at most ``max_error``, and at most half of the share that the other class has
    there, so that "always the frequent answer" never passes. A group is decided only with
    ``min_group`` different keys in the training part. ``check_share`` of all cases goes to the
    expensive judge whatever the classifier thinks. Among the last ``window`` checked decisions of
    a class or a group, more disagreement than the allowed rate explains stops it until the next
    :meth:`train`, which then starts in shadow again.

    ``version`` names the rules of the expensive judge; :meth:`new_rules` forgets everything.
    The log holds at most ``max_log`` verdicts. ``seed`` makes splits, training and checks
    repeatable. For one event loop; :meth:`train` computes without awaiting.
    """

    def __init__(
        self,
        expensive: Callable[[Case], Awaitable[bool]],
        *,
        version: str,
        max_error: float = 0.05,
        confidence: float = 0.95,
        held_out: float = 0.3,
        min_group: int = 30,
        min_decided: int | None = None,
        check_share: float = 0.05,
        window: int = 200,
        max_log: int = 20_000,
        dimensions: int = 2**16,
        epochs: int = 8,
        seed: int = 0,
    ) -> None:
        if not 0 < max_error < 0.5 or not 0 < confidence < 1:
            raise ValueError("0 < max_error < 0.5 and 0 < confidence < 1 must hold")
        if not 0 < held_out < 1 or not 0 < check_share <= 1:
            raise ValueError("0 < held_out < 1 and 0 < check_share <= 1 must hold")
        if min(min_group, window, max_log, dimensions, epochs) < 1:
            raise ValueError("min_group, window, max_log, dimensions and epochs must be at least 1")
        if min_decided is None:  # twice what it takes to pass without a single error
            min_decided = 2 * math.ceil(math.log(1 - confidence) / math.log(1 - max_error))
        if min_decided < 1:
            raise ValueError("min_decided must be at least 1")
        self._expensive = expensive
        self.version = version
        self._max_error, self._alpha = max_error, 1 - confidence
        self._held_out, self._min_group, self._min_decided = held_out, min_group, min_decided
        self._check_share, self._window = check_share, window
        self._dimensions, self._epochs, self._seed = dimensions, epochs, seed
        self._log: deque[_Logged] = deque(maxlen=max_log)
        self._coin = random.Random(seed)
        self.counts = LearnedCounts()
        self._reset(None)
        self.live = False

    def _reset(self, model: _Model | None) -> None:
        self._model = model
        self._recent: dict[object, deque[bool]] = {}
        self._stopped: set[object] = set()

    @property
    def borders(self) -> Borders | None:
        return None if self._model is None else self._model.borders

    @property
    def stopped(self) -> frozenset[object]:
        """What the checks have stopped: ``True``, ``False`` for a class, names of groups."""
        return frozenset(self._stopped)

    def new_rules(self, version: str) -> None:
        """The expensive judge now decides by other rules: forget log, model and checks."""
        if version != self.version:
            self.version = version
            self._log.clear()
            self._reset(None)
            self.live = False

    def add(self, case: Case, yes: bool, *, version: str, uniform: bool = True) -> bool:
        """Put a verdict of the expensive judge into the log; ``False`` if it is of other rules.

        ``uniform=False`` for a verdict of a case that was picked because it was hard or odd: it
        is used to fit, never to choose the borders.
        """
        if version != self.version:
            return False
        self._log.append(
            _Logged(self._features(case), self._key(case), case.group, bool(yes), uniform)
        )
        return True

    def train(self) -> Borders:
        """Fit on the log and choose the borders on verdicts whose keys were not used to fit.

        The result may allow nothing. It is then the honest one: the log does not show that the
        rule can be learned.
        """
        fit: list[_Logged] = []
        unseen: dict[str, _Logged] = {}  # one verdict for each key: copies prove nothing more
        for entry in self._log:
            if not self._is_held(entry.key):
                fit.append(entry)
            elif entry.uniform:
                unseen[entry.key] = entry
        keys_of: Counter[str] = Counter(group for group, _ in {(e.group, e.key) for e in fit})
        groups = frozenset(g for g, many in keys_of.items() if many >= self._min_group)
        weights, bias = self._fit(fit)
        scored = [
            (_probability(weights, bias, entry.features), entry.yes)
            for entry in unseen.values()
            if entry.group in groups
        ]
        if len({entry.yes for entry in fit}) < 2:
            scored = []
        borders_of: dict[bool, float | None] = {}
        limits: dict[bool, float] = {}
        for answer in (True, False):
            other = sum(yes != answer for _, yes in scored) / max(1, len(scored))
            limits[answer] = min(self._max_error, other / 2)
            borders_of[answer] = self._border(scored, answer, limits[answer])
        was_stopped = bool(self._stopped)
        borders = Borders(borders_of[True], borders_of[False], len(fit), len(scored), groups)
        self._reset(_Model(weights, bias, borders, limits))
        self.counts.shadow_confident = self.counts.shadow_disagreed = 0
        if was_stopped or (borders.yes_above is None and borders.no_below is None):
            self.live = False
        return borders

    def go_live(self) -> None:
        """Let confident cases be decided without the expensive judge."""
        borders = self.borders
        if borders is None or (borders.yes_above is None and borders.no_below is None):
            raise RuntimeError("nothing has passed the error limit; train on more verdicts")
        self.live = True

    async def judge(self, case: Case) -> Judgement:
        """The verdict. An error of the expensive judge is raised and nothing is noted."""
        version, model = self.version, self._model
        probability = None
        decision = None
        if model is not None:
            probability = _probability(model.weights, model.bias, self._features(case))
            decision = self._decide(model, case.group, probability)
        coin = self._coin.random() < self._check_share
        live = self.live
        if live and decision is not None and not coin:
            self.counts.learned += 1
            return Judgement(decision, "learned", version, probability)
        yes = bool(await self._expensive(case))
        self.counts.expensive += 1
        answer = Judgement(yes, "expensive", version, probability)
        if version != self.version:  # the rules changed while the judge was at work
            return answer
        if decision is not None and model is self._model:
            if live:
                self._note(case.group, decision, yes != decision)
            else:
                self.counts.shadow_confident += 1
                self.counts.shadow_disagreed += yes != decision
        everything = (
            not live
            or model is None
            or (model.borders.yes_above is None and model.borders.no_below is None)
        )
        self.add(case, yes, version=version, uniform=everything or coin)
        return answer

    def _decide(self, model: _Model, group: str, probability: float) -> bool | None:
        borders = model.borders
        if group not in borders.groups or group in self._stopped:
            return None
        if borders.yes_above is not None and probability >= borders.yes_above:
            return None if True in self._stopped else True
        if borders.no_below is not None and probability <= borders.no_below:
            return None if False in self._stopped else False
        return None

    def _note(self, group: str, decision: bool, wrong: bool) -> None:
        self.counts.checked += 1
        self.counts.disagreed += wrong
        assert self._model is not None
        for name, rate in ((decision, self._model.limits[decision]), (group, self._max_error)):
            recent = self._recent.setdefault(name, deque(maxlen=self._window))
            recent.append(wrong)
            errors = sum(recent)
            if errors and 1 - _below(errors - 1, len(recent), rate) < self._alpha:
                self._stopped.add(name)

    def _border(
        self, scored: Sequence[tuple[float, bool]], answer: bool, limit: float
    ) -> float | None:
        """The widest border that passes, testing from the surest cases outwards.

        The tests are made in an order that the scores fix, not the verdicts, and stop at the
        first failure. So choosing among many borders does not weaken the confidence.
        """
        if limit <= 0:
            return None
        side = sorted(
            ((p, yes) for p, yes in scored if (p > 0.5 if answer else p < 0.5)),
            reverse=answer,
        )
        border, errors = None, 0
        for number, (probability, yes) in enumerate(side, 1):
            errors += yes != answer
            tied = number < len(side) and side[number][0] == probability
            if tied or number < self._min_decided:
                continue
            if _below(errors, number, limit) > self._alpha:
                break
            border = probability
        return border

    def _is_held(self, key: str) -> bool:
        digest = blake2b(f"{self._seed}:{key}".encode(), digest_size=8).digest()
        return int.from_bytes(digest, "big") < self._held_out * 2**64

    @staticmethod
    def _key(case: Case) -> str:
        if case.key is not None:
            return case.key
        words = sorted(set(_WORD.findall(_DIGITS.sub("0", case.text.lower()))))
        return blake2b(" ".join(words).encode(), digest_size=16).hexdigest()

    def _features(self, case: Case) -> tuple[int, ...]:
        names = {f"w {word}" for word in _WORD.findall(case.text.lower())}
        names.add(f"g {case.group}")
        return tuple(sorted({zlib.crc32(name.encode()) % self._dimensions for name in names}))

    def _fit(self, entries: list[_Logged]) -> tuple[dict[int, float], float]:
        weights: dict[int, float] = {}
        bias = 0.0
        order = list(range(len(entries)))
        pick = random.Random(self._seed)
        for epoch in range(self._epochs):
            pick.shuffle(order)
            rate = 1.0 / (1 + epoch)
            for index in order:
                entry = entries[index]
                value = 1 / math.sqrt(len(entry.features))
                step = rate * (_probability(weights, bias, entry.features) - entry.yes)
                bias -= step * 0.2
                for place in entry.features:
                    weight = weights.get(place, 0.0)
                    weights[place] = weight - step * value - rate * 1e-4 * weight
        return weights, bias


def _probability(weights: dict[int, float], bias: float, features: tuple[int, ...]) -> float:
    total = sum(weights.get(place, 0.0) for place in features)
    score = bias + total / math.sqrt(len(features))
    return 1 / (1 + math.exp(-max(-30.0, min(30.0, score))))
