"""The usual way: look for the closer anew at every opener."""

from __future__ import annotations

from collections.abc import Sequence

from velopt.serialization.remembered_closer.optimized import DEFAULT_PAIRS, Pair, Span


def _closer(text: str, pair: Pair, content: int) -> int:
    at = text.find(pair.closer, content + 1)
    while at >= 0:
        slashes = 0
        while slashes < at and text[at - slashes - 1] == "\\":
            slashes += 1
        fits = not slashes % 2 and not (pair.tight and text[at - 1].isspace())
        if fits:
            break
        at = text.find(pair.closer, at + 1)
    if at >= 0 and pair.one_line and text.find("\n", content, at) >= 0:
        return -1
    return at


def scan_markup(text: str, pairs: Sequence[Pair] = DEFAULT_PAIRS) -> list[Span]:
    """The same result as the remembering scanner. Quadratic when openers have no closer."""
    spans: list[Span] = []
    plain = ""
    at = 0
    while at < len(text):
        if text[at] == "\\" and at + 1 < len(text):
            plain += text[at + 1]
            at += 2
            continue
        for pair in pairs:
            if not text.startswith(pair.opener, at):
                continue
            content = at + len(pair.opener)
            end = _closer(text, pair, content)
            if end < 0:
                continue
            if plain:
                spans.append(Span("text", plain))
                plain = ""
            spans.append(Span(pair.name, text[content:end]))
            at = end + len(pair.closer)
            break
        else:
            plain += text[at]
            at += 1
    if plain:
        spans.append(Span("text", plain))
    return spans
