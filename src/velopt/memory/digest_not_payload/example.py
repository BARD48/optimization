"""Find repeated messages without keeping them."""

from __future__ import annotations

from velopt.bench.data import text
from velopt.memory._held import held_bytes
from velopt.memory.digest_not_payload import SeenDigests, canonical_digest
from velopt.memory.digest_not_payload.baseline import SeenPayloads


def main() -> None:
    source = text(1000)
    bodies = [source[start : start + 2500] for start in range(100)]
    messages = [{"from": n % 7, "body": bodies[n * 37 % 100]} for n in range(1000)]
    digests, payloads = SeenDigests(), SeenPayloads()
    ours = [digests.add(message) for message in messages]
    theirs = [payloads.add(message) for message in messages]
    print(f"{len(messages)} messages, {ours.count(False)} of them repeats")
    print("same repeats found:", ours == theirs)
    print(f"payloads kept: {held_bytes(payloads):>9,} bytes")
    print(f"digests kept:  {held_bytes(digests):>9,} bytes")

    print(
        "order of keys matters:",
        canonical_digest({"a": 1, "b": 2}) != canonical_digest({"b": 2, "a": 1}),
    )
    print(
        "1, 1.0, True and '1' give",
        len({canonical_digest(v) for v in (1, 1.0, True, "1")}),
        "digests",
    )


if __name__ == "__main__":
    main()
