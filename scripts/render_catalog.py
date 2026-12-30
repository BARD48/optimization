"""Write CATALOG.md from catalog.toml. ``--check`` only says whether it is up to date."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from velopt.render import render_catalog  # noqa: E402


def main() -> int:
    target = ROOT / "CATALOG.md"
    text = render_catalog()
    if "--check" in sys.argv[1:]:
        current = target.read_text(encoding="utf-8") if target.is_file() else ""
        print("up to date" if current == text else "CATALOG.md is out of date")
        return 0 if current == text else 1
    target.write_text(text, encoding="utf-8", newline="\n")
    print(target.name)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
