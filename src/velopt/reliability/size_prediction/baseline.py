"""The usual way: evaluate with Python and look at the size of what came out."""

from __future__ import annotations

from velopt.reliability.size_prediction.optimized import MAX_BITS, MAX_TEXT, TooLarge


def eval_then_check(
    expression: str, *, max_bits: int = MAX_BITS, max_text: int = MAX_TEXT
) -> int | float | str:
    """Taking the built-in names away does not bound the work, and does not make ``eval`` safe."""
    value: int | float | str = eval(expression, {"__builtins__": {}}, {})
    if isinstance(value, str) and len(value) > max_text:
        raise TooLarge(f"a text longer than {max_text} characters")
    if isinstance(value, int) and value.bit_length() > max_bits:
        raise TooLarge(f"a number with more than {max_bits} bits")
    return value
