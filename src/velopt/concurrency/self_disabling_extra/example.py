"""The preview comes after a fast main call, goes after a slow one, and is tried again later."""

from __future__ import annotations

import asyncio

from velopt.concurrency.self_disabling_extra import OptionalExtra


async def demonstrate() -> None:
    now = 0.0
    extras = OptionalExtra(fast=1.0, again_after=60.0, clock=lambda: now)

    async def preview() -> str:
        return "a preview"

    for seconds, pause in ((0.4, 1), (0.4, 1), (3.0, 1), (0.4, 1), (0.4, 60), (0.4, 1)):

        async def main_call(seconds: float = seconds) -> str:
            nonlocal now
            await asyncio.sleep(0.001)  # the preview has time to come first
            now += seconds
            return "the result"

        shown: list[str] = []
        view = extras.view("service", shown.append)
        view.offer(preview)
        await view.finish(main_call)
        print(f"at {now:5.1f} s: shown {shown}, the main call took {seconds} s")
        now += pause
    await extras.aclose()


def main() -> None:
    asyncio.run(demonstrate())


if __name__ == "__main__":
    main()
