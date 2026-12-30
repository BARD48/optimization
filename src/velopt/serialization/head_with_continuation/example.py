"""Three search results in one small response; the large one is read on, piece by piece."""

from __future__ import annotations

from velopt.serialization.head_with_continuation import Continuations, UnknownHandle


def main() -> None:
    results = [
        "a short answer",
        " ".join(f"line-{number}" for number in range(400)),
        "another short answer",
    ]
    with Continuations() as conversation:
        excerpts = conversation.fit(results, budget=300)
        print(f"{sum(map(len, results))} characters of results, 300 bytes of room:")
        for excerpt in excerpts:
            shown = str(excerpt).replace(excerpt.handle or "-", "<handle>")
            print("  " + shown.replace("\n", "\n  "))
        pieces, handle = [excerpts[1].text], excerpts[1].handle
        while handle:
            more = conversation.read(handle, budget=1000)
            pieces.append(more.text)
            handle = more.handle
        print(
            f"read on in {len(pieces) - 1} steps; nothing missing: {''.join(pieces) == results[1]}"
        )
    try:
        conversation.read(excerpts[1].handle or "", budget=1000)
    except UnknownHandle:
        print("after the conversation the handle is unknown")


if __name__ == "__main__":
    main()
