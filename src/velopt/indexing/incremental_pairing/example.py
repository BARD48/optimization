"""Contacts that may be the same person: pairs appear, change and vanish with the contacts."""

from __future__ import annotations

from velopt.indexing.incremental_pairing import PairKeeper

Contact = dict[str, str]


def keys(contact: Contact) -> set[str]:
    return {contact["mail"], contact["phone"]}


def matches(a: Contact, b: Contact) -> bool:
    return a["mail"] == b["mail"] or a["phone"] == b["phone"]


def main() -> None:
    keeper = PairKeeper(keys, matches)
    steps = [
        ("ann", {"mail": "ann@example.org", "phone": "11"}),
        ("bob", {"mail": "bob@example.org", "phone": "22"}),
        ("a. smith", {"mail": "ann@example.org", "phone": "33"}),
        ("bobby", {"mail": "b@example.org", "phone": "22"}),
        ("a. smith", {"mail": "al@example.org", "phone": "33"}),
    ]
    for name, contact in steps:
        change = keeper.put(name, contact)
        print(f"put {name:<9} added={sorted(change.added)} retracted={sorted(change.retracted)}")
    print(f"remove bob    retracted={sorted(keeper.remove('bob').retracted)}")
    print(f"comparisons: {keeper.compared}; missed by the keys: {len(keeper.full_pass())}")


if __name__ == "__main__":
    main()
