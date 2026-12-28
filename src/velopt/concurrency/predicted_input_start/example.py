"""A sentence looks finished before the speaker is silent."""

from __future__ import annotations

import asyncio

from velopt.concurrency.predicted_input_start import PredictedStart


async def _answer(text: str) -> str:
    await asyncio.sleep(0.01)
    return f"answer to {text!r}"


async def _talk() -> None:
    starter: PredictedStart[str, str] = PredictedStart(_answer)
    for probable, final in [("what time is it", "what time is it"), ("call Ann", "call Anna")]:
        starter.propose(probable)
        await asyncio.sleep(0.02)
        result = await starter.confirm(final)
        how = "from the early start" if result.speculated else "started again"
        print(f"{result.value} ({how})")
    await starter.discard()
    print(starter.counts)


def main() -> None:
    asyncio.run(_talk())


if __name__ == "__main__":
    main()
