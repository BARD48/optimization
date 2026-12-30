"""Put as many whole items as possible into a message of limited size.

Joining everything and cutting the end off breaks one item in the middle and drops all after it
without a word, however important they are. Here items are chosen whole, by priority, and each one
that has no room is named by a short pointer, so the reader knows what there is to ask for.
"""

from __future__ import annotations

from bisect import bisect_right
from collections.abc import Callable, Iterable
from dataclasses import dataclass


@dataclass(frozen=True)
class PackItem:
    name: str  #: how a pointer and the result refer to it
    text: str
    priority: float = 0.0  #: higher goes first; among equals, the one that came first


@dataclass(frozen=True)
class Packed:
    """The message, and what became of each item, by name and in the order of the items."""

    text: str
    whole: tuple[str, ...]
    cut: tuple[str, ...]  #: shortened and marked; only with ``cut_mark``
    pointed: tuple[str, ...]  #: named by a pointer instead of their text
    unnamed: tuple[str, ...]  #: not even that; the last line of the text says how many


def _pointer(item: PackItem) -> str:
    return f"[{item.name}: {len(item.text)} characters, left out]"


def _more(count: int) -> str:
    return f"[{count} more left out]"


def pack_whole(
    items: Iterable[PackItem],
    budget: int,
    *,
    separator: str = "\n\n",
    measure: Callable[[str], int] = len,
    pointer: Callable[[PackItem], str] = _pointer,
    more: Callable[[int], str] = _more,
    pointer_share: float = 0.25,
    cut_mark: str | None = None,
) -> Packed:
    """Choose whole items by priority until ``budget`` is used up, and point at the others.

    ``measure(text) <= budget`` holds for the result, separators and pointers included. The pieces
    stand in the order of ``items``. Pointers take room only from what whole items leave, but
    ``pointer_share`` of the budget is kept free for them as long as they need it. Those that do
    not fit even so are counted in a last line made by ``more``.

    An item larger than the whole budget is pointed at like any other. With ``cut_mark``, it gets
    the room that is left when its turn comes instead, and ends with this mark.

    ``measure`` must be additive, such as ``len`` or the number of UTF-8 bytes: the size of two
    joined texts is the sum of their sizes. The same arguments always give the same result. Raises
    ``ValueError`` for a negative budget, a share outside 0 to 1, an empty ``cut_mark`` or a
    priority that is not a number.
    """
    entries = list(items)
    if budget < 0 or not 0 <= pointer_share <= 1 or cut_mark == "":
        raise ValueError("budget from 0 up, pointer_share from 0 to 1, cut_mark not empty")
    if any(entry.priority != entry.priority for entry in entries):
        raise ValueError("a priority must be a number")
    gap = measure(separator)
    left = budget + gap  # every piece is counted with one separator, which is one too many
    order = sorted(range(len(entries)), key=lambda number: -entries[number].priority)
    # A pointer that is not shorter than its item is useless; the item itself takes its place.
    short = [min(entry.text, pointer(entry), key=measure) for entry in entries]
    claim = [measure(text) + gap for text in short]
    open_claims = sum(claim)
    reserve = max(int(pointer_share * budget), measure(more(len(entries))) + gap)
    pieces: dict[int, str] = {}
    cut: set[int] = set()

    for number in order:
        text, others = entries[number].text, open_claims - claim[number]
        size, room = measure(text) + gap, left - min(others, reserve)
        if size > room and cut_mark is not None and size > budget + gap:
            keep = _longest_start(text, room - gap - measure(cut_mark), measure)
            if keep > 0:
                text = text[:keep] + cut_mark
                size = measure(text) + gap
                cut.add(number)
        if size <= room:
            pieces[number] = text
            left -= size
            open_claims = others

    waiting = [number for number in order if number not in pieces]
    tail = 0 if open_claims <= left else measure(more(len(waiting))) + gap
    pointed = set()
    for number in waiting:
        if claim[number] <= left - tail:
            pieces[number] = short[number]
            left -= claim[number]
            if short[number] is not entries[number].text:
                pointed.add(number)
    unnamed = set(range(len(entries))) - pieces.keys()

    lines = [pieces[number] for number in sorted(pieces)]
    if unnamed and measure(more(len(unnamed))) + gap <= left:
        lines.append(more(len(unnamed)))

    def names(numbers: Iterable[int]) -> tuple[str, ...]:
        return tuple(entries[number].name for number in sorted(numbers))

    return Packed(
        text=separator.join(lines),
        whole=names(pieces.keys() - cut - pointed),
        cut=names(cut),
        pointed=names(pointed),
        unnamed=names(unnamed),
    )


def _longest_start(text: str, room: int, measure: Callable[[str], int]) -> int:
    """How many characters from the start of ``text`` fit into ``room``; below 1 if none does."""
    return bisect_right(range(len(text) + 1), room, key=lambda end: measure(text[:end])) - 1
