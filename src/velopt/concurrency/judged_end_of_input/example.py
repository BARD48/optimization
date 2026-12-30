"""Words of two commands arrive with pauses; a small rule plays the judge."""

from __future__ import annotations

import asyncio

from velopt.concurrency.judged_end_of_input import CompleteInput, EndOfInput, Question


async def _looks_complete(words: tuple[str, ...]) -> bool:
    await asyncio.sleep(0.005)
    return words[-1] not in {"the", "a", "to", "and"}


async def _talk(words: asyncio.Queue[str | None]) -> None:
    for word, pause in [("open", 0.01), ("the", 0.15), ("door", 0.3), ("thanks", 0.01)]:
        await words.put(word)
        await asyncio.sleep(pause)
    await words.put(None)


async def _listen() -> None:
    loop = asyncio.get_running_loop()
    end: EndOfInput[str] = EndOfInput(
        quiet=0.05, minimum=0.08, again=0.2, long_quiet=0.4, judge_limit=0.1
    )
    words: asyncio.Queue[str | None] = asyncio.Queue()
    speaker = asyncio.create_task(_talk(words))
    reading = asyncio.create_task(words.get())
    judging: dict[asyncio.Task[bool], Question[str]] = {}
    while True:
        while (step := end.poll(loop.time())) is not None:
            if isinstance(step, CompleteInput):
                print(f"{' '.join(step.pieces)!r} ({step.reason})")
            else:
                judging[asyncio.create_task(_looks_complete(step.pieces))] = step
        due = end.next_due()
        wait = None if due is None else max(0.0, due - loop.time())
        done, _ = await asyncio.wait(
            {reading, *judging}, timeout=wait, return_when=asyncio.FIRST_COMPLETED
        )
        for task in judging.keys() & done:
            verdict = None if task.exception() else task.result()
            end.answer(judging.pop(task), verdict, loop.time())
        if reading in done:
            word = reading.result()
            if word is None:
                break
            end.add(word, loop.time())
            reading = asyncio.create_task(words.get())
    if (rest := end.flush()) is not None:
        print(f"{' '.join(rest.pieces)!r} ({rest.reason})")
    await speaker


def main() -> None:
    asyncio.run(_listen())


if __name__ == "__main__":
    main()
