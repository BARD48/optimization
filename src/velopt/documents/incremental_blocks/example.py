"""Check a short text line by line as it grows, and show which block is checked when."""

from __future__ import annotations

from velopt.documents.incremental_blocks import BlockChecker

LINES = [
    "A first paragraph\n",
    "of two lines.\n",
    "\n",
    "```python\n",
    "print('code')\n",
    "\n",
    "print('more')\n",
    "```\n",
    "The end.\n",
]


def main() -> None:
    asked: list[str] = []

    def length(block: str) -> int:
        asked.append(block)
        return len(block)

    checker, text = BlockChecker(length), ""
    for line in LINES:
        text += line
        asked.clear()
        verdicts = checker.update(text)
        print(f"+ {line.rstrip()!r:22} blocks: {verdicts!s:14} checked now: {len(asked)}")
    print(f"text: {len(text)} characters, checked in all steps: {checker.checked_characters}")


if __name__ == "__main__":
    main()
