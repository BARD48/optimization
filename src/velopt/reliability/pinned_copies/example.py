"""A limit in Python with a copy in SQL, and what happens when somebody edits one of them."""

from __future__ import annotations

import tempfile
from pathlib import Path

from velopt.reliability.pinned_copies import Definition, RuleChanged, RulePin

RULE = "LARGEST = 100\n\ndef allowed(size):\n    return 0 < size <= LARGEST\n"
COPY = "CREATE VIEW allowed AS\n  SELECT * FROM files\n  WHERE size > 0 AND size <= 100;\n"


def main() -> None:
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        pin = RulePin(
            "allowed sizes",
            [
                Definition("rules.py", "LARGEST"),
                Definition("rules.py", "allowed"),
                Definition("views.sql", between=("CREATE VIEW allowed", ";")),
            ],
            root=root,
            store=root / "pins.json",
        )

        def write(rule: str, copy: str = COPY) -> None:
            (root / "rules.py").write_text(rule, encoding="utf-8")
            (root / "views.sql").write_text(copy, encoding="utf-8")

        def check(what: str) -> None:
            try:
                pin.check()
                print(f"{what}: as reviewed")
            except RuleChanged as error:
                print(f"{what}: {error}")

        write(RULE)
        pin.review("both allow sizes from 1 to 100")
        check("nothing changed")
        write(RULE.replace("(size):", "( size ):  # in megabytes"))
        check("a comment")
        write(RULE.replace("100", "200"))
        check("a new limit")
        write(RULE.replace("100", "200"), COPY.replace("100", "200"))
        pin.review("raised to 200 in both places")
        check("reviewed")


if __name__ == "__main__":
    main()
