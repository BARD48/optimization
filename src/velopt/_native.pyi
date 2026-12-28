"""The compiled extension. It is optional: import it in a ``try`` and keep a Python path.

Every function returns ``None`` for input it leaves to Python. Options must be valid already: a
wrong type or a negative size raises ``TypeError`` or ``OverflowError``.
"""

from collections.abc import Sequence
from typing import final

from typing_extensions import Buffer

__version__: str

@final
class WordScanner:
    """Finds whole words of a fixed list in ASCII text. Made by ``word_scanner``."""

    def find(self, text: str) -> list[tuple[int, int, int]] | None: ...

def word_scanner(words: Sequence[str], ignore_case: bool) -> WordScanner | None: ...
def find_member(data: bytes, name: str) -> tuple[int, int] | None: ...
def vectors_to_text(
    data: bytes, dims: int | None, normalize: bool, decimals: int
) -> list[str] | None: ...
def parse_vectors(data: bytes) -> list[list[float]] | None: ...
def normalize_vectors(rows: Sequence[Sequence[float]]) -> list[list[float]] | None: ...
def format_vectors(rows: Sequence[Sequence[float]], decimals: int) -> list[str] | None: ...
def join_fixed(values: Buffer, decimals: int, separator: str) -> str | None: ...
def dot_many(matrix: Buffer, query: Buffer, threads: int = 1) -> list[float] | None: ...
def sum_of_squares(values: Buffer) -> float | None: ...
def sum_of_squares_of_objects(values: Sequence[float]) -> float | None: ...
def encode_png(
    pixels: Buffer,
    width: int,
    height: int,
    channels: int,
    stride: int,
    level: int,
    up: bool,
) -> bytes | None: ...
