"""How often does the detour through text give another half?"""

from __future__ import annotations

import struct

from experiments.vectors.half_precision_exact import baseline, half_direct, half_like_text
from velopt.bench.data import vectors


def differing(one: bytes, other: bytes) -> int:
    return sum(
        a != b for a, b in zip(memoryview(one).cast("H"), memoryview(other).cast("H"), strict=True)
    )


def main() -> None:
    vector = vectors(1, 20_000)[0]
    for decimals in (4, 6, 9):
        text = baseline.half_through_text(vector, decimals)
        same, direct = half_like_text(vector, decimals), half_direct(vector)
        print(
            f"{decimals} decimals, {len(vector):,} components: "
            f"{differing(text, same)} differ if the detour is imitated, "
            f"{differing(text, direct):,} if it is left out"
        )
    value = 0.04884342
    for name, data in (
        ("rounded once", half_direct([value])),
        ("through text", baseline.half_through_text([value])),
    ):
        print(f"{value} {name}: {struct.unpack('<e', data)[0]!r}")


if __name__ == "__main__":
    main()
