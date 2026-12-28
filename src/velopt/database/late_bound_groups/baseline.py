"""The usual way: every record holds the list of everybody who may see it."""

from __future__ import annotations

from collections.abc import Collection, Mapping


class ExpandedIndex:
    """Readers written out per record, and written again when a group changes.

    ``members`` maps a group to its members, users and groups; ``records`` maps a record to the
    names it allows and denies. ``rewritten`` counts the records written after a change.
    """

    def __init__(
        self,
        members: Mapping[str, Collection[str]],
        records: Mapping[int, tuple[Collection[str], Collection[str]]],
    ) -> None:
        self.members = {group: set(names) for group, names in members.items()}
        self.records = dict(records)
        self.rewritten = 0
        self.readers = {key: self._expand(key) for key in self.records}

    def _everybody(self, name: str) -> set[str]:
        found: set[str] = set()
        waiting = [name]
        while waiting:
            next_name = waiting.pop()
            if next_name not in found:
                found.add(next_name)
                waiting.extend(self.members.get(next_name, ()))
        return found

    def _expand(self, key: int) -> tuple[frozenset[str], frozenset[str]]:
        allow, deny = self.records[key]
        return (
            frozenset().union(*(self._everybody(name) for name in allow)),
            frozenset().union(*(self._everybody(name) for name in deny)),
        )

    def set_members(self, group: str, names: Collection[str]) -> None:
        """Change a group and rewrite every record that lists it, directly or through another."""
        self.members[group] = set(names)
        touched = {group}
        grown = True
        while grown:
            grown = False
            for parent, inside in self.members.items():
                if parent not in touched and not touched.isdisjoint(inside):
                    touched.add(parent)
                    grown = True
        for key, (allow, deny) in self.records.items():
            if not touched.isdisjoint(allow) or not touched.isdisjoint(deny):
                self.readers[key] = self._expand(key)
                self.rewritten += 1

    def visible(self, identity: str) -> list[int]:
        return [
            key
            for key, (allow, deny) in self.readers.items()
            if identity in allow and identity not in deny
        ]
