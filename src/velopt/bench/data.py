"""Synthetic data for benchmarks and tests: made by code, the same on every run and machine."""

from __future__ import annotations

import json
import random
from dataclasses import dataclass
from functools import lru_cache
from itertools import accumulate
from typing import Any

_SYLLABLES = [
    "ba",
    "ce",
    "di",
    "fo",
    "gu",
    "ha",
    "je",
    "ki",
    "lo",
    "mu",
    "na",
    "pe",
    "ri",
    "so",
    "tu",
    "va",
    "we",
    "xi",
    "yo",
    "zu",
    "çe",
    "ğı",
    "ış",
    "ör",
    "şü",
    "é",
    "ñ",
]


@lru_cache(maxsize=32)
def _vocabulary(seed: int) -> tuple[list[str], list[float], tuple[Any, ...]]:
    """Words, their running weights, and the state of the generator after making them."""
    pick = random.Random(seed)
    made = ["".join(pick.choices(_SYLLABLES, k=pick.randint(1, 4))) for _ in range(2000)]
    return made, list(accumulate(1 / (rank + 1) for rank in range(len(made)))), pick.getstate()


def words(count: int, seed: int = 1) -> list[str]:
    """Made-up words, some with letters outside ASCII. Many repeat, as in real text."""
    vocabulary, running_weights, state = _vocabulary(seed)
    pick = random.Random()
    pick.setstate(state)
    return pick.choices(vocabulary, cum_weights=running_weights, k=count)


def text(count: int, seed: int = 1) -> str:
    """Sentences of ``count`` words altogether."""
    chosen, lines, start = words(count, seed), [], 0
    pick = random.Random(seed + 1)
    while start < count:
        size = pick.randint(5, 14)
        lines.append(" ".join(chosen[start : start + size]).capitalize() + ".")
        start += size
    return " ".join(lines)


def records(count: int, seed: int = 1, note_words: int = 12) -> list[dict[str, Any]]:
    """Rows with a key, a few small fields and one long one."""
    pick = random.Random(seed)
    pool = words(max(2000, note_words * 40), seed)
    return [
        {
            "id": number,
            "name": " ".join(pick.choices(pool, k=2)),
            "group": f"group-{pick.randrange(50)}",
            "score": round(pick.uniform(0, 100), 3),
            "active": pick.random() < 0.8,
            "note": " ".join(pick.choices(pool, k=note_words)),
        }
        for number in range(count)
    ]


def vectors(count: int, dimensions: int, seed: int = 1) -> list[list[float]]:
    """Bell-shaped components around zero.

    Made of additions only: ``gauss`` goes through the platform's math library, whose last bit
    differs between systems.
    """
    draw = random.Random(seed).random
    return [
        [(draw() + draw() + draw() + draw() - 2.0) / 16 for _ in range(dimensions)]
        for _ in range(count)
    ]


def vector_answer(count: int, dimensions: int, seed: int = 1) -> bytes:
    """A JSON answer that carries numbered vectors, shuffled, and a small count at its end."""
    items = [
        {"index": index, "vector": vector}
        for index, vector in enumerate(vectors(count, dimensions, seed))
    ]
    random.Random(seed + 7).shuffle(items)
    body = {
        "items": items,
        "note": 'has "usage" and {braces} inside',
        "usage": {"units": count * 7},
    }
    return json.dumps(body).encode()


@dataclass(frozen=True)
class RawImage:
    """Rows of 8 bit pixels, each row ``stride`` bytes long."""

    pixels: bytes
    width: int
    height: int
    mode: str
    stride: int


def raw_image(kind: str, width: int, height: int, mode: str = "RGB", padding: int = 0) -> RawImage:
    """A page to encode. ``kind``: ``flat``, ``text``, ``scan`` (text on noisy paper), ``photo``."""
    channels = {"L": 1, "LA": 2, "RGB": 3, "RGBA": 4}[mode]
    pick = random.Random(f"{kind}-{width}-{height}-{mode}")
    size = width * channels
    white = int.from_bytes(b"\xff" * size, "little")
    three_bits = int.from_bytes(b"\x07" * size, "little")
    glyphs = [bytes(pick.choice((0, 255)) for _ in range(8 * 8)) for _ in range(64)]
    line = [pick.randrange(80) for _ in range(width // 8 + 1)]
    rows = []
    for y in range(height):
        if kind == "photo":
            shade = [
                int(127 + 90 * ((x / width) - 0.5) + 60 * (y / height)) for x in range(0, width, 16)
            ]
            ramp = b"".join(bytes((min(255, max(0, s)),)) * (16 * channels) for s in shade)[:size]
            row = int.from_bytes(ramp, "little")
        elif kind == "flat":
            row = white
        else:
            if y % 20 == 0:
                line = [pick.randrange(80) for _ in range(width // 8 + 1)]
            if y % 20 < 8:
                cells = [
                    glyphs[g][(y % 20) * 8 : (y % 20) * 8 + 8] if g < 64 else b"\xff" * 8
                    for g in line
                ]
                grey = b"".join(cells)[:width]
                row = int.from_bytes(
                    grey if channels == 1 else b"".join(bytes((v,)) * channels for v in grey),
                    "little",
                )
            else:
                row = white
        if kind in ("scan", "photo"):
            row ^= int.from_bytes(pick.randbytes(size), "little") & three_bits
        rows.append(row.to_bytes(size, "little") + b"\xaa" * padding)
    return RawImage(b"".join(rows), width, height, mode, size + padding)
