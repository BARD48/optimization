"""The same trace points, first with nobody listening, then with an exporter."""

from __future__ import annotations

from velopt.measurement.free_when_off import SpanRecord, Tracer

described = 0


def describe(words: list[str]) -> str:
    """An attribute that costs something."""
    global described
    described += 1
    return " ".join(sorted(set(words)))[:40]


def parse(tracer: Tracer, text: str) -> int:
    words = text.split()
    with tracer.span("parse", words=len(words), sample=lambda: describe(words)) as span:
        longest = max(map(len, words))
        span.set("longest", longest)
    return longest


def main() -> None:
    tracer, records = Tracer(), list[SpanRecord]()
    text = "a trace point that nobody reads should cost next to nothing"
    results = [parse(tracer, text) for _ in range(1000)]
    print(f"off: {len(results)} calls, attributes worked out {described} times")
    tracer.export = records.append
    results.append(parse(tracer, text))
    print(f"on:  1 call, attributes worked out {described} time")
    print("exported:", records[0].name, records[0].attributes)
    print("same result every time:", len(set(results)) == 1)


if __name__ == "__main__":
    main()
