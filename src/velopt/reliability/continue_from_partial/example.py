"""A slow writer is cut off twice. Its text is continued, and a repetition at the joint removed."""

from __future__ import annotations

from velopt.reliability.continue_from_partial import OutputPart, continue_output

TEXT = "The store was full. Old files were removed first, then the service came back by itself."


def main() -> None:
    cuts = [30, 25]

    def write(beginning: str) -> OutputPart:
        # This writer repeats the last 15 characters before it goes on.
        start = max(0, len(beginning) - 15)
        size = cuts.pop(0) if cuts else len(TEXT)
        text = TEXT[start : start + size]
        finished = start + size >= len(TEXT)
        print(f"  asked to go on after {len(beginning):>2} characters, writes {text!r}")
        return OutputPart(text, finished, {"characters": len(text)})

    print("a writer that can continue:")
    result = continue_output(write, can_continue=True)
    print(f"  complete={result.complete} in {result.parts} parts, usage {result.usage}")
    print(f"  the same as without interruptions: {result.text == TEXT}")

    cuts.append(30)
    print("a writer that cannot:")
    result = continue_output(write, can_continue=False)
    print(f"  complete={result.complete}, text {result.text!r}")


if __name__ == "__main__":
    main()
