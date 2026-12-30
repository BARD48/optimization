"""Requests whose body can be read only once, most of them ordinary, one unusual, one damaged."""

from __future__ import annotations

import json
from collections.abc import Callable

from velopt.native.decline_to_python import NativeFirst, native_function


def request(body: bytes) -> Callable[[], bytes]:
    """A body that is gone after the first read, as on a socket."""
    waiting = [body]
    return lambda: waiting.pop()


def main() -> None:
    find = native_function("find_member")

    def native(body: bytes) -> str | None:
        span = find(body, "name") if find else None
        return None if span is None or span[0] < 0 else str(json.loads(body[slice(*span)]))

    def python(body: bytes) -> str:
        return str(json.loads(body)["name"])

    route = NativeFirst(native if find else None, python)
    deep = b"[" * 300 + b"]" * 300
    for title, body in (
        ("ordinary", b'{"name": "first", "size": 1}'),
        ("ordinary", b'{"name": "second", "size": 2}'),
        ("very deep", b'{"name": "third", "tree": ' + deep + b"}"),
        ("cut short", b'{"name": "four'),
    ):
        try:
            print(f"{title:<10} {route(request(body))}")
        except ValueError as error:
            print(f"{title:<10} {type(error).__name__} from the Python route")
    print(f"compiled extension installed: {find is not None}")
    print(f"routes: {route.counts()}")


if __name__ == "__main__":
    main()
