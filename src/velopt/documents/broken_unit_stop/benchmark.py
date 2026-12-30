"""Pages of structured text, of which one goes wrong half way: read to the end, or stop."""

from __future__ import annotations

from collections.abc import Callable, Iterable, Iterator

from velopt.bench import Suite, Variant
from velopt.bench.data import words
from velopt.documents.broken_unit_stop import baseline, optimized

JudgedText = optimized.JudgedText


def page(rows: int, seed: int = 1) -> str:
    """A sound page: paragraphs and tables, each with the range of lines it was read from."""
    pool = words(rows * 8 + 8, seed)
    units, line = [], 0
    for number in range(rows):
        part = " ".join(pool[number * 8 : number * 8 + 8])
        if number % 5 == 4:
            cells = "".join(f"[[row]]{word} | {number}[[/row]]" for word in part.split()[:4])
            units.append(f"[[table lines={line}-{line + 4}]]{cells}[[/table]]")
            line += 4
        else:
            units.append(f"[[text lines={line}-{line + 1}]]{part}[[/text]]")
            line += 1
    return "\n".join(units)


def lines_of(name: str, attributes: str) -> tuple[int, int] | None:
    """The place function: ``lines=3-7`` in the attributes."""
    if not attributes:
        return None
    first, last = attributes.removeprefix("lines=").split("-")
    return int(first), int(last)


def lost(sound: str, limit: int) -> str:
    """Half a sound page, then lines with a counter until the length limit: no exact loop."""
    cut = sound.index("\n", len(sound) // 2) + 1
    turns = "".join(f"entry {n}: see above.\n" for n in range(limit // 17 + 1))
    return (sound[:cut] + "[[text lines=100000-100001]]" + turns)[:limit]


def chunks(whole: str, size: int = 5) -> Iterator[str]:
    """Stands for a model that produces a few characters at a time."""
    for at in range(0, len(whole), size):
        yield whole[at : at + size]


def _with(read: Callable[[Iterable[str]], JudgedText]) -> Callable[[list[str]], list[JudgedText]]:
    return lambda texts: [read(chunks(whole)) for whole in texts]


def _guarded(stream: Iterable[str]) -> JudgedText:
    return optimized.read_until_broken(stream, optimized.BrokenUnitGuard(place=lines_of))


def only_broken_text_lost(expected: list[JudgedText], result: list[JudgedText]) -> bool:
    """A sound page is whole. Of the other, everything before the offending unit is there."""
    for number, (full, kept) in enumerate(zip(expected, result, strict=True)):
        if number != 1:
            if kept.broken is not None or kept.text != full.text:
                return False
        elif (
            kept.broken is None
            or kept.text != full.text[: kept.broken.unit]
            or not kept.text.rstrip().endswith(("[[/text]]", "[[/table]]"))
            or kept.broken.unit != full.text.index("[[text lines=100000")
        ):
            return False
    return True


def _texts(rows: int) -> list[str]:
    """Two sound pages and, between them, one that goes wrong and runs to its limit."""
    sound = page(rows, 2)
    return [sound, lost(page(rows, 3), 2 * len(sound)), page(rows, 4)]


SUITE = Suite(
    technique="documents.broken_unit_stop",
    variants=(
        Variant("read to the end", _with(baseline.read_all)),
        Variant("stop at the broken unit", _with(_guarded)),
    ),
    datasets={
        "small": lambda: _texts(20),
        "medium": lambda: _texts(100),
        "large": lambda: _texts(500),
    },
    equivalent=only_broken_text_lost,
    observe=lambda results: {
        "characters_read": sum(result.characters_read for result in results),
        "broken": sum(result.broken is not None for result in results),
    },
    time_is_secondary=True,
    notes="the generator here is free, so only the guard's own cost shows in the time;"
    " two pages of three are sound, and for them the guard is pure cost",
)
