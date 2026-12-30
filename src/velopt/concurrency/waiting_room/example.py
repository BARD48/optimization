"""Seven visitors, two places, and a line for three."""

from __future__ import annotations

import asyncio

from velopt.concurrency.waiting_room import RoomFull, StartTooLate, WaitingRoom


async def visit(room: WaitingRoom, name: str, patience: float) -> None:
    try:
        place = room.enter(start_within=patience)
    except (RoomFull, StartTooLate) as error:
        print(f"{name}: refused, {error}")
        return
    print(f"{name}: position {place.position}, starts in about {place.estimate * 1000:.0f} ms")
    async with place:
        await asyncio.sleep(0.05)
    print(f"{name}: done")


async def demonstrate() -> None:
    room = WaitingRoom(places=2, waiting=3, expected=0.05)
    names = ("Ada", "Ben", "Cem", "Dora", "Eve", "Finn", "Gus")
    async with asyncio.TaskGroup() as group:
        for name in names:
            group.create_task(visit(room, name, patience=0.04 if name == "Dora" else 1.0))
    async with room.enter() as place:
        print(f"later: position {place.position}, average {room.average * 1000:.0f} ms")


def main() -> None:
    asyncio.run(demonstrate())


if __name__ == "__main__":
    main()
