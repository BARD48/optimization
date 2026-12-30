"""Two requests at the same time; in each of them three parts ask for the user."""

from __future__ import annotations

import asyncio

from velopt.caching.request_memo import memo, request_scope

queries: list[str] = []


@memo
async def load_user(name: str) -> dict[str, str]:
    queries.append(name)
    await asyncio.sleep(0.001)
    return {"name": name}


async def handle(name: str) -> int:
    with request_scope():
        users = await asyncio.gather(*(load_user(name) for _ in range(3)))
        return len({id(user) for user in users})


async def _run() -> None:
    objects = await asyncio.gather(handle("ada"), handle("ada"))
    print(f"two requests with three parts each: {len(queries)} queries")
    print(f"different user objects seen inside each request: {objects}")
    queries.clear()
    await load_user("ada")
    await load_user("ada")
    print(f"two calls outside of any request: {len(queries)} queries")


def main() -> None:
    queries.clear()
    asyncio.run(_run())


if __name__ == "__main__":
    main()
