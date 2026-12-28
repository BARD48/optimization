"""Which checks does a change need?"""

from __future__ import annotations

from velopt.indexing.affected_only import DependencyMap, affected_jobs

PROJECT = DependencyMap(
    uses={
        "app/text.py": [],
        "app/prices.py": ["app/text.py", "data/taxes.json"],
        "app/mail.py": ["app/text.py"],
        "data/taxes.json": [],
        "tests/test_prices.py": ["app/prices.py"],
        "tests/test_mail.py": ["app/mail.py"],
    },
    jobs={"prices": ["tests/test_prices.py"], "mail": ["tests/test_mail.py"]},
)


def main() -> None:
    for changed in (
        ["data/taxes.json"],
        ["app/text.py"],
        ["app/new.py"],
        [],
        None,
    ):
        chosen = affected_jobs(changed, PROJECT)
        print(f"{changed!s:20} -> {', '.join(chosen.jobs) or 'nothing'}  ({chosen.reason})")
    tenth = affected_jobs(["app/mail.py"], PROJECT, runs_since_full=9, full_every=10)
    print(f"{'the tenth run':20} -> {', '.join(tenth.jobs)}  ({tenth.reason})")


if __name__ == "__main__":
    main()
