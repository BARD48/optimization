"""One account, a token that lives for 100 seconds, and a clock that the example moves."""

from __future__ import annotations

import asyncio

from velopt.caching.expiring_credential import Grant, TokenKeeper, TokenRefused


async def _run() -> None:
    now, fetched, revoked = [0.0], [0], set[str]()

    async def fetch(account: str, refresh: str | None) -> Grant:
        fetched[0] += 1
        await asyncio.sleep(0)
        return Grant(f"secret-{fetched[0]}", expires_in=100, refresh=f"once-{fetched[0]}")

    async def service(secret: str) -> str:
        if secret in revoked:
            raise TokenRefused
        return "ok"

    async with TokenKeeper(fetch, margin=10, clock=lambda: now[0]) as keeper:
        await asyncio.gather(*(keeper.call("billing", service) for _ in range(50)))
        print(f" 0 s: 50 callers at once, {fetched[0]} fetch")
        print(f"      in a log it looks like this: {await keeper.get('billing')}")
        now[0] = 89
        await keeper.call("billing", service)
        print(f"89 s: still {fetched[0]} fetch")
        now[0] = 91
        await keeper.call("billing", service)
        print(f"91 s: {fetched[0]} fetches, the token was replaced before its end")
        revoked.add("secret-2")
        answer = await keeper.call("billing", service)
        print(f"91 s: revoked early, the call is repeated once: {answer}, {fetched[0]} fetches")


def main() -> None:
    asyncio.run(_run())


if __name__ == "__main__":
    main()
