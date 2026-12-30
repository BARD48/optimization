"""Two users of one tenant ask for the same report, and two different keys look alike."""

from __future__ import annotations

from contextvars import ContextVar

from velopt.caching.scoped_keys import NoScope, ScopedCache, scoped_key
from velopt.caching.scoped_keys.baseline import JoinedCache, joined_key

ADMIN = {"tenant": "acme", "role": "admin", "version": 7}
GUEST = {"tenant": "acme", "role": "guest", "version": 7}


def main() -> None:
    scope: ContextVar[dict[str, object] | None] = ContextVar("scope", default=None)
    joined: JoinedCache[str] = JoinedCache({}, current=lambda: scope.get() or {})
    scoped: ScopedCache[str] = ScopedCache(
        {}, fields=("tenant", "role", "version"), current=scope.get
    )
    scope.set(ADMIN)
    joined.set("salaries", "the full table")
    scoped.set("salaries", "the full table")
    scope.set(GUEST)
    print("an administrator has stored a report; a guest asks for it")
    print(f"joined key: {joined.get('salaries')}")
    print(f"scoped key: {scoped.get('salaries')}")

    print('are ("a", "b:c") and ("a:b", "c") the same key?')
    print(f"joined key: {joined_key(ADMIN, 'a', 'b:c') == joined_key(ADMIN, 'a:b', 'c')}")
    print(f"scoped key: {scoped_key(ADMIN, 'a', 'b:c') == scoped_key(ADMIN, 'a:b', 'c')}")

    scope.set(None)
    try:
        scoped.get("salaries")
    except NoScope as error:
        print(f"without a scope nothing is read: {error}")


if __name__ == "__main__":
    main()
