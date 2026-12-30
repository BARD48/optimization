"""The usual way: the parts go out in the order in which the program happened to write them."""

from __future__ import annotations

import json
from collections.abc import Iterable

from velopt.caching.stable_prefix.optimized import Part


def order_parts(parts: Iterable[Part]) -> list[Part]:
    return list(parts)


def encode_parts(parts: Iterable[Part]) -> bytes:
    """Members keep the order in which they were put into their mapping."""
    lines = [json.dumps([part.name, part.content], ensure_ascii=False) for part in parts]
    return "".join(f"{line}\n" for line in lines).encode()


def common_prefix(first: bytes | str, second: bytes | str) -> int:
    """One comparison for each byte."""
    at = 0
    for one, other in zip(first, second, strict=False):
        if one != other:
            break
        at += 1
    return at
