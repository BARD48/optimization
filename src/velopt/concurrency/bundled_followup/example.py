"""An edit comes back together with what a checker says about it."""

from __future__ import annotations

import asyncio
from collections.abc import Sequence

from velopt.concurrency.bundled_followup import with_checks


async def _edit() -> list[str]:
    return ["total = 1 +", "name = 'ok'"]


async def _syntax(lines: Sequence[str]) -> list[str]:
    return [f"unfinished: {line!r}" for line in lines if line.endswith("+")]


async def _slow(lines: Sequence[str]) -> list[str]:
    await asyncio.sleep(10)
    return []


async def _work() -> None:
    answer = await with_checks(
        _edit, {"syntax": _syntax, "types": _slow}, changed=lambda lines: lines, timeout=0.05
    )
    print(f"step result: {answer.result}")
    print(f"findings: {dict(answer.findings)}")
    print(f"not checked: {dict(answer.unchecked)}")


def main() -> None:
    asyncio.run(_work())


if __name__ == "__main__":
    main()
