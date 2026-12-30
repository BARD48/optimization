"""Two requests of one session, written as they come and with the stable parts first."""

from __future__ import annotations

from velopt.caching.stable_prefix import Part, common_prefix, encode_parts, order_parts

RULES = "Answer in one sentence. Name the source. Say so when you do not know. " * 8


def request(minute: int, question: str) -> list[Part]:
    return [
        Part("time", f"2030-01-01T10:{minute:02}"),
        Part("reader", {"language": "en", "units": "metric"}, "session"),
        Part("rules", RULES, "constant"),
        Part("options", {"tools": {"search", "convert"}, "limit": 5}, "constant"),
        Part("question", question),
    ]


def main() -> None:
    pair = [request(1, "How far is the moon?"), request(2, "How heavy is it?")]
    written = [encode_parts(parts) for parts in pair]
    ordered = [encode_parts(order_parts(parts)) for parts in pair]
    print("order:", ", ".join(part.name for part in order_parts(pair[0])))
    for name, (first, second) in (("as written", written), ("ordered", ordered)):
        same = common_prefix(first, second)
        print(f"{name:<10}: the second request repeats {same} of its {len(second)} bytes")


if __name__ == "__main__":
    main()
