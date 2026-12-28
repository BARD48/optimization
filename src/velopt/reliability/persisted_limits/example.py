"""A client learns how large a request may be, and does not have to learn it again."""

from __future__ import annotations

import tempfile

from velopt.reliability.persisted_limits import LearnedState

REAL_LIMIT = 900  # what the server accepts; the clients do not know it


def _send_all(limits: LearnedState) -> int:
    """Send with the current limit and halve it after each refusal. Returns the refusals."""
    refused = 0
    while limits.get("batch") > REAL_LIMIT:
        refused += 1
        limits.learn("batch", limits.get("batch") // 2)
    return refused


def main() -> None:
    now = [1_000_000.0]  # a clock that this example moves by hand

    def start(instance: str, folder: str) -> LearnedState:
        return LearnedState(folder, instance, {"batch": 10_000}, ttl=3600, clock=lambda: now[0])

    with tempfile.TemporaryDirectory() as folder:
        for title, instance in (("first start", "a"), ("restart", "a"), ("another one", "b")):
            limits = start(instance, folder)
            print(f"{title}: begins with {limits.get('batch')}", end=", ")
            print(f"{_send_all(limits)} refusals, now {limits.get('batch')}")
        print(f"b wants 5000 and gets {limits.learn('batch', 5000)}: a's lesson still counts")
        now[0] += 3601
        print(f"after an hour everything is forgotten: {start('b', folder).get('batch')}")


if __name__ == "__main__":
    main()
