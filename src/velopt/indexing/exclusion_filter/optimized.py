"""Say who is allowed by the shorter of two lists: those who are, or those who are not.

The two lists mean the same for all members that are known when the filter is made. They differ for
members that appear later, and for rows that have no value. So the caller must say what is to
happen to new members, and ``None`` is treated the same way in both forms.
"""

from __future__ import annotations

from collections.abc import Hashable, Iterable
from dataclasses import dataclass
from typing import Any, Literal


@dataclass(frozen=True, slots=True)
class MemberFilter:
    """Which values pass. ``kind`` tells how ``members`` is to be read.

    ``include``: only the members pass. ``exclude``: all but the members pass. ``None`` never
    counts as a member; whether it passes is said by ``none_passes``.
    """

    kind: Literal["include", "exclude"]
    members: frozenset[Hashable]
    none_passes: bool

    def __call__(self, value: Hashable) -> bool:
        if value is None:
            return self.none_passes
        return (value in self.members) is (self.kind == "include")

    def as_dict(self) -> dict[str, Any]:
        """A plain form to send elsewhere. Members are sorted if they can be compared."""
        members: list[Any] = list(self.members)
        try:
            members.sort()
        except TypeError:
            members.sort(key=repr)
        return {"kind": self.kind, "members": members, "none_passes": self.none_passes}


def choose_filter(
    allowed: Iterable[Hashable],
    universe: Iterable[Hashable],
    *,
    new_members: Literal["deny", "allow", "either"],
) -> MemberFilter:
    """The shortest filter that lets exactly the ``allowed`` members of ``universe`` pass.

    ``universe`` holds all members known now. ``new_members`` says what the filter must do with a
    value that is in neither: ``"deny"`` it (an include list, whatever its length), ``"allow"`` it
    (an exclude list), or ``"either"``, if there can be none, for example because the filter is
    made again whenever a member is added. Only ``"either"`` leaves a choice; the shorter list
    wins, and the include list if both are equally long.

    ``None`` among ``allowed`` means that rows without a value pass; otherwise they do not. An
    allowed value that is missing from ``universe`` passes in both forms.
    """
    if new_members not in ("deny", "allow", "either"):
        raise ValueError(f"new_members must be 'deny', 'allow' or 'either', not {new_members!r}")
    included = frozenset(allowed)
    none_passes = None in included
    included -= {None}
    excluded = frozenset(universe) - included - {None}
    if new_members == "allow" or (new_members == "either" and len(excluded) < len(included)):
        return MemberFilter("exclude", excluded, none_passes)
    return MemberFilter("include", included, none_passes)
