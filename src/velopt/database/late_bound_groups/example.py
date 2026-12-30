"""One person joins a team: what has to be written, with expanded records and with group names."""

from __future__ import annotations

from velopt.database.late_bound_groups import GroupResolver, baseline, may_see


def main() -> None:
    members = {"staff": {"sales", "legal"}, "sales": {"ada"}, "legal": {"bo"}, "banned": set()}
    records = {n: ({"staff"}, {"banned"}) for n in range(1000)}
    index = baseline.ExpandedIndex(members, records)

    def direct(identity: str) -> list[str] | None:
        found = [group for group, names in members.items() if identity in names]
        return found or None

    def parents(groups: frozenset[str]) -> dict[str, list[str]]:
        return {g: [p for p, names in members.items() if g in names] for g in groups}

    resolver = GroupResolver(direct, parents)
    members["sales"] = {"ada", "cy"}
    index.set_members("sales", members["sales"])
    held = resolver.principals("cy")
    allow, deny = records[0]
    print(f"cy is now in: {sorted(held)}")
    print(f"sees record 0: {may_see(held, allow, deny)}, expanded: {0 in index.visible('cy')}")
    print(f"records rewritten with expanded lists: {index.rewritten}, with group names: 0")


if __name__ == "__main__":
    main()
