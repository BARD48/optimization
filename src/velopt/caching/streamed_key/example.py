"""Make keys for requests that differ in what matters, and in what does not."""

from __future__ import annotations

from velopt.caching.streamed_key import UnknownField, digest_fields

RELEVANT = ("model", "messages")
IGNORED = ("request_id",)


def main() -> None:
    first = {"model": "m", "messages": [{"role": "user", "content": "hello"}], "request_id": 1}
    again = {"request_id": 2, "messages": [{"content": "hello", "role": "user"}], "model": "m"}
    other = {**first, "model": "n"}
    keys = [digest_fields(request, RELEVANT, ignored=IGNORED) for request in (first, again, other)]
    print(f"key of the first request: {keys[0][:16]}...")
    print(f"another id, another order of names: same key: {keys[0] == keys[1]}")
    print(f"another model:                      same key: {keys[0] == keys[2]}")
    try:
        digest_fields({**first, "language": "de"}, RELEVANT, ignored=IGNORED)
    except UnknownField as error:
        print(f"a field nobody has decided about: {error}")


if __name__ == "__main__":
    main()
