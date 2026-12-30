"""Keep decisions when a rule changes, except those the change can turn around.

A new "deny" can only turn an allowed request into a denied one, and only if it applies to it. So
of thousands of cached decisions usually a handful must be made again, not all of them.
"""

from __future__ import annotations

import threading
from collections import OrderedDict
from collections.abc import Callable, Hashable, Iterable, Sequence
from dataclasses import dataclass
from typing import Any, Generic, TypeVar

Request = TypeVar("Request", bound=Hashable)
Matches = Callable[[Any, Request], bool]


@dataclass(frozen=True)
class Rule:
    """``condition`` says which requests the rule applies to; ``effect`` what it then does.

    Rules are compared with ``==``: a rule with the same ``id`` and another effect or condition is
    a changed rule.
    """

    id: Hashable
    effect: str
    condition: Any


def deny_overrides(rules: Sequence[Rule], matches: Matches[Request], request: Request) -> bool:
    """Allowed if at least one "allow" applies and no "deny" does.

    Raises :class:`ValueError` for a rule with another effect.
    """
    allowed = False
    for rule in rules:
        if rule.effect not in ("allow", "deny"):
            raise ValueError(f"rule {rule.id!r} has an unknown effect: {rule.effect!r}")
        if matches(rule.condition, request):
            if rule.effect == "deny":
                return False
            allowed = True
    return allowed


class RuleCache(Generic[Request]):
    """Remembers up to ``max_decisions`` answers of ``evaluate(rules, matches, request)``.

    ``matches(condition, request)`` must depend on nothing but its arguments. An ``evaluate`` of
    your own must keep three promises: a rule that does not match has no influence; one more
    "allow" never forbids, and one more "deny" never permits; the order of the rules does not
    matter. Rules that work in another way need another effect. A change of such a rule makes the
    cache forget everything, because nobody can say what it touches. Thread-safe.
    """

    def __init__(
        self,
        rules: Iterable[Rule],
        matches: Matches[Request],
        *,
        evaluate: Callable[[Sequence[Rule], Matches[Request], Request], bool] = deny_overrides,
        max_decisions: int = 100_000,
    ) -> None:
        if max_decisions < 1:
            raise ValueError("max_decisions must be at least 1")
        self._matches = matches
        self._evaluate = evaluate
        self._max_decisions = max_decisions
        self._lock = threading.RLock()
        self._rules = _by_id(rules)
        self._generation = 0
        self._decisions: OrderedDict[Request, bool] = OrderedDict()

    def decide(self, request: Request) -> bool:
        """Whether ``request`` is allowed under the present rules."""
        with self._lock:
            known = self._decisions.get(request)
            if known is not None:
                self._decisions.move_to_end(request)
                return known
            rules, generation = tuple(self._rules.values()), self._generation
        decision = bool(self._evaluate(rules, self._matches, request))
        with self._lock:
            # Made under rules that have been replaced meanwhile: right to return, not to keep.
            if generation == self._generation:
                self._decisions[request] = decision
                if len(self._decisions) > self._max_decisions:
                    self._decisions.popitem(last=False)
        return decision

    def replace(self, rules: Iterable[Rule]) -> int:
        """Use ``rules``, the complete new list, from now on. Returns how many decisions it cost.

        If ``matches`` raises, the exception reaches the caller, and the new rules are in use with
        no decision kept.
        """
        new = _by_id(rules)
        with self._lock:
            old, self._rules = self._rules, new
            # A changed rule is an old one that goes and a new one that comes.
            gone = [rule for key, rule in old.items() if new.get(key) != rule]
            come = [rule for key, rule in new.items() if old.get(key) != rule]
            if not gone and not come:
                return 0
            self._generation += 1
            before = len(self._decisions)
            kept, self._decisions = self._decisions, OrderedDict()
            if all(rule.effect in ("allow", "deny") for rule in (*gone, *come)):
                turning = {
                    True: _conditions(come, "deny") + _conditions(gone, "allow"),
                    False: _conditions(come, "allow") + _conditions(gone, "deny"),
                }
                for request, decision in list(kept.items()):
                    if any(self._matches(condition, request) for condition in turning[decision]):
                        del kept[request]
                self._decisions = kept
            return before - len(self._decisions)

    def __len__(self) -> int:
        """Number of decisions that are remembered."""
        return len(self._decisions)


def _by_id(rules: Iterable[Rule]) -> dict[Hashable, Rule]:
    found: dict[Hashable, Rule] = {}
    for rule in rules:
        if rule.id in found:
            raise ValueError(f"two rules have the id {rule.id!r}")
        found[rule.id] = rule
    return found


def _conditions(rules: Iterable[Rule], effect: str) -> list[Any]:
    return [rule.condition for rule in rules if rule.effect == effect]
