"""Wait for a slow service with and without the input still in memory."""

from __future__ import annotations

import asyncio
import weakref

from velopt.memory.drop_input_early import AlreadyTaken, Handoff
from velopt.memory.drop_input_early.baseline import Kept


class Document(bytearray):
    """A bytearray that can be watched through a weak reference."""


async def handle(document: Handoff[Document] | Kept[Document], alive: weakref.ref[Document]) -> str:
    title = bytes(document.take()[:5]).decode()
    await asyncio.sleep(0.01)  # the slow service
    state = "still in memory" if alive() is not None else "gone"
    return f"{title}: during the wait the document was {state}"


async def compare() -> None:
    for holder in (Kept, Handoff):
        document = Document(b"title" + bytes(1_000_000))
        alive = weakref.ref(document)
        held = holder(document)
        del document
        print(f"{holder.__name__:8}", await handle(held, alive))


def main() -> None:
    asyncio.run(compare())
    once = Handoff("payload")
    print("first take:", once.take())
    try:
        once.take()
    except AlreadyTaken as error:
        print("second take:", error)
    again = Handoff("payload", reload=lambda: "payload, read again")
    print("with a loader:", again.take(), "/", again.take())


if __name__ == "__main__":
    main()
