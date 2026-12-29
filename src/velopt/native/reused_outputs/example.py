"""Split many numbers into mantissa and exponent, and read character boxes of a page."""

from __future__ import annotations

import ctypes
import ctypes.util
import sys
from importlib.util import find_spec
from typing import Any

from velopt.native.reused_outputs import baseline, read_each


def c_frexp() -> Any:
    """``frexp`` of the C maths library: returns the mantissa, writes the exponent."""
    name = "msvcrt" if sys.platform == "win32" else ctypes.util.find_library("m")
    function = ctypes.CDLL(name).frexp
    function.argtypes = [ctypes.c_double, ctypes.POINTER(ctypes.c_int)]
    function.restype = ctypes.c_double
    return function


def _boxes() -> None:
    import pypdfium2 as pdfium
    import pypdfium2.raw as raw

    from velopt.bench.pdfs import Page, make_pdf

    with pdfium.PdfDocument(make_pdf([Page(lines=["Total: 1,250.00"])])) as document:
        page = document[0]
        textpage = page.get_textpage()
        count = textpage.count_chars()
        # The library writes left, right, bottom, top and returns 0 on failure.
        rows = read_each(
            raw.FPDFText_GetCharBox, range(count), [ctypes.c_double] * 4, fixed=(textpage,)
        )
        same = [(left, bottom, right, top) for left, right, bottom, top in rows] == [
            textpage.get_charbox(index) for index in range(count)
        ]
        print(f"{count} character boxes, same as the wrapper of the library: {same}")
        textpage.close()
        page.close()


def main() -> None:
    frexp = c_frexp()  # looked up once
    numbers = [0.0, 1.0, -6.5, 1e-9, 2.0**40]
    rows = read_each(frexp, numbers, [ctypes.c_int], succeeded=None)
    for number, (mantissa, exponent) in zip(numbers, rows, strict=True):
        print(f"{number!r:>16} = {mantissa!r} * 2**{exponent}")
    print(
        "same as with new holders:",
        rows == baseline.read_each(frexp, numbers, [ctypes.c_int], succeeded=None),
    )
    if find_spec("pypdfium2") is not None:
        _boxes()


if __name__ == "__main__":
    main()
