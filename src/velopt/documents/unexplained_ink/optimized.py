"""What can be seen on a page that its text layer does not say?

A page can carry a readable text layer and also a picture, a formula or a stamp. Deciding for the
whole page either loses the picture or sends every page to an expensive reader. Here the page is
rendered small and grey, the dark pixels inside the boxes of the text layer's characters are taken
away, and what is left is grouped into regions. Only those need a fine rendering; the text of the
text layer stays exactly as it is.

:func:`find_regions` works on plain bytes. :func:`find_unexplained` applies it to a page opened
with pypdfium2.
"""

from __future__ import annotations

import math
from collections.abc import Iterable
from dataclasses import dataclass

import pypdfium2 as pdfium
import pypdfium2.raw as pdfium_raw

#: A rectangle ``(left, top, right, bottom)`` in pixels; rows are counted from the top.
Box = tuple[float, float, float, float]
PixelBox = tuple[int, int, int, int]


@dataclass(frozen=True)
class InkRegions:
    """What the boxes do not explain, and the signs that the boxes themselves are wrong."""

    regions: tuple[PixelBox, ...]
    #: Unexplained groups that are smaller than ``min_cells``: not to be read, but not forgotten.
    specks: tuple[PixelBox, ...]
    #: Character boxes that were too large to be believed and explain nothing.
    oversized_boxes: int
    #: Character boxes with no dark pixel in them: the text layer says what cannot be seen.
    boxes_without_ink: int


def find_regions(
    grey: bytes,
    width: int,
    height: int,
    characters: Iterable[Box] = (),
    rulings: Iterable[Box] = (),
    *,
    stride: int | None = None,
    dark: int = 230,
    margin: float = 0.0,
    cell: int = 4,
    gap: int = 3,
    min_cells: int = 2,
    max_box_share: float = 0.05,
) -> InkRegions:
    """Find the dark parts of a grey image that lie outside all boxes.

    ``grey`` holds ``height`` rows of one byte per pixel, ``stride`` bytes apart; a pixel below
    ``dark`` is ink. The boxes of ``characters`` and ``rulings`` are grown by ``margin`` pixels,
    and the ink inside them counts as explained. A character box that covers more than
    ``max_box_share`` of the image is ignored and counted. Ink is then collected in cells of
    ``cell`` pixels; cells with at most ``gap`` empty cells between them, also diagonally, belong to
    one group. Groups of fewer than ``min_cells`` cells are specks. Regions that overlap are
    joined. Regions and specks are pixel boxes, right and bottom exclusive, ordered from the top.
    """
    stride = width if stride is None else stride
    if width < 1 or height < 1 or stride < width or len(grey) < stride * (height - 1) + width:
        raise ValueError("the image does not have the given size")
    if not 0 < dark <= 256 or cell < 1 or gap < 0 or min_cells < 1 or not margin >= 0:
        raise ValueError("dark, cell, gap, min_cells or margin out of range")
    table = bytes(value < dark for value in range(256))
    ink = [grey[at : at + width].translate(table) for at in range(0, height * stride, stride)]
    left_over = [bytearray(row) for row in ink]
    oversized = blank = 0
    limit = max_box_share * width * height
    for boxes, checked in ((characters, True), (rulings, False)):
        for box in boxes:
            x0 = max(0, math.floor(box[0] - margin))
            y0 = max(0, math.floor(box[1] - margin))
            x1 = min(width, math.ceil(box[2] + margin))
            y1 = min(height, math.ceil(box[3] + margin))
            if checked and (box[2] - box[0]) * (box[3] - box[1]) > limit:
                oversized += 1
                continue
            if checked and not any(ink[y].find(1, x0, x1) >= 0 for y in range(y0, y1)):
                blank += 1
            if x1 > x0:
                empty = bytes(x1 - x0)
                for y in range(y0, y1):
                    left_over[y][x0:x1] = empty

    cells = [0] * ((height + cell - 1) // cell)  # one bit per cell, one number per row of cells
    for y, row in enumerate(left_over):
        x = row.find(1)
        while x >= 0:
            column = x // cell
            cells[y // cell] |= 1 << column
            x = row.find(1, (column + 1) * cell)

    groups = _groups(cells, gap)
    regions: list[PixelBox] = []
    specks: list[PixelBox] = []
    for count, (x0, y0, x1, y1) in groups:
        box = (x0 * cell, y0 * cell, min(width, x1 * cell), min(height, y1 * cell))
        (regions if count >= min_cells else specks).append(box)
    return InkRegions(_joined(regions), _ordered(specks), oversized, blank)


def _groups(cells: list[int], gap: int) -> list[tuple[int, PixelBox]]:
    """Connected cells as ``(number of cells, box in cells)``, by runs and union-find."""
    runs: list[tuple[int, int, int]] = []  # row, first column, column behind the last
    parent: list[int] = []

    def root(number: int) -> int:
        while parent[number] != number:
            parent[number] = parent[parent[number]]
            number = parent[number]
        return number

    rows: list[list[int]] = []
    for y, bits in enumerate(cells):
        here: list[int] = []
        while bits:
            first = (bits & -bits).bit_length() - 1
            shifted = bits >> first
            length = (~shifted & (shifted + 1)).bit_length() - 1
            bits &= ~(((1 << length) - 1) << first)
            number = len(runs)
            runs.append((y, first, first + length))
            parent.append(number)
            near = [n for row in rows[max(0, y - gap - 1) :] for n in row] + here[-1:]
            for other in near:
                _, begin, end = runs[other]
                if first - end <= gap and begin - (first + length) <= gap:
                    parent[root(other)] = root(number)
            here.append(number)
        rows.append(here)
    found: dict[int, list[int]] = {}
    for number, (y, begin, end) in enumerate(runs):
        box = found.setdefault(root(number), [0, begin, y, end, y + 1])
        box[0] += end - begin
        box[1] = min(box[1], begin)
        box[3] = max(box[3], end)
        box[4] = y + 1
    return [(count, (x0, y0, x1, y1)) for count, x0, y0, x1, y1 in found.values()]


def _ordered(boxes: list[PixelBox]) -> tuple[PixelBox, ...]:
    return tuple(sorted(boxes, key=lambda box: (box[1], box[0])))


def _joined(boxes: list[PixelBox]) -> tuple[PixelBox, ...]:
    """Unite boxes that overlap, so that no pixel is read twice."""
    done: list[PixelBox] = []
    for box in boxes:
        while True:
            for at, other in enumerate(done):
                if (
                    box[0] < other[2]
                    and other[0] < box[2]
                    and box[1] < other[3]
                    and other[1] < box[3]
                ):
                    del done[at]
                    box = (
                        min(box[0], other[0]),
                        min(box[1], other[1]),
                        max(box[2], other[2]),
                        max(box[3], other[3]),
                    )
                    break
            else:
                break
        done.append(box)
    return _ordered(done)


@dataclass(frozen=True)
class Region:
    """One rectangle of a page, in two systems.

    ``page`` is ``(left, bottom, right, top)`` in the page's own coordinates, those of its
    character boxes. ``view`` is ``(left, top, right, bottom)`` in points of the page as it is
    shown, after crop box and rotation, counted from the top left.
    """

    page: Box
    view: Box

    def pixel_box(self, scale: float, size: tuple[float, float]) -> PixelBox:
        """The region in pixels of the page rendered at ``scale``; ``size`` is ``get_size()``."""
        left, top, right, bottom = self.view
        return (
            max(0, math.floor(left * scale)),
            max(0, math.floor(top * scale)),
            min(math.ceil(size[0] * scale), math.ceil(right * scale)),
            min(math.ceil(size[1] * scale), math.ceil(bottom * scale)),
        )


@dataclass(frozen=True)
class PageInk:
    """The unexplained regions of one page; counts as in :class:`InkRegions`."""

    regions: tuple[Region, ...]
    specks: tuple[Region, ...]
    oversized_boxes: int
    boxes_without_ink: int
    #: Characters of the text layer whose boxes were used.
    characters: int


def find_unexplained(
    page: pdfium.PdfPage,
    *,
    rulings: Iterable[Box] = (),
    scale: float = 1.0,
    margin: float = 2.0,
    dark: int = 230,
    cell: int = 4,
    gap: int = 3,
    min_cells: int = 2,
    max_box_share: float = 0.05,
) -> PageInk:
    """Return the regions of an open page that show something its text layer does not explain.

    The page is rendered grey with annotations at ``scale`` (1 is 72 pixels per inch). ``margin``
    points are added around every character box. ``rulings`` are rectangles that are known and
    need no reading, such as table lines and borders, as ``(left, bottom, right, top)`` in page
    coordinates. Only printable characters that are not white space explain anything; unreadable
    signs stay unexplained and so lie in a region. ``cell``, ``gap`` and ``min_cells`` are as in
    :func:`find_regions`. Crop box and rotation are taken into account. PDFium allows one thread
    at a time in the whole process.
    """
    if not scale > 0 or not margin >= 0:
        raise ValueError("scale must be above 0 and margin not negative")
    bitmap = page.render(scale=scale, grayscale=True)
    try:
        width, height, stride = bitmap.width, bitmap.height, bitmap.stride
        grey = bytes(bitmap.buffer)
        convert = bitmap.get_posconv(page)
        # Page and pixel coordinates differ by a shift, a scale and quarter turns.
        origin = convert.to_page(0, 0)
        across = convert.to_page(width, 0)
        down = convert.to_page(0, height)
    finally:
        bitmap.close()
    ax, ay = (across[0] - origin[0]) / width, (across[1] - origin[1]) / width
    bx, by = (down[0] - origin[0]) / height, (down[1] - origin[1]) / height
    determinant = ax * by - ay * bx

    def pixels(box: Box) -> Box:
        xs, ys = [], []
        for x, y in ((box[0], box[1]), (box[2], box[3])):
            dx, dy = x - origin[0], y - origin[1]
            xs.append((dx * by - dy * bx) / determinant)
            ys.append((dy * ax - dx * ay) / determinant)
        return min(xs), min(ys), max(xs), max(ys)

    def region(box: PixelBox) -> Region:
        x0, y0, x1, y1 = box
        xs = [origin[0] + x * ax + y * bx for x, y in ((x0, y0), (x1, y1))]
        ys = [origin[1] + x * ay + y * by for x, y in ((x0, y0), (x1, y1))]
        return Region(
            (min(xs), min(ys), max(xs), max(ys)),
            (x0 / scale, y0 / scale, x1 / scale, y1 / scale),
        )

    characters = [pixels(box) for box in _character_boxes(page)]
    found = find_regions(
        grey,
        width,
        height,
        characters,
        [pixels(box) for box in rulings],
        stride=stride,
        dark=dark,
        margin=margin * scale,
        cell=cell,
        gap=gap,
        min_cells=min_cells,
        max_box_share=max_box_share,
    )
    return PageInk(
        tuple(map(region, found.regions)),
        tuple(map(region, found.specks)),
        found.oversized_boxes,
        found.boxes_without_ink,
        len(characters),
    )


def _character_boxes(page: pdfium.PdfPage) -> list[Box]:
    """The loose box of every readable character. A text layer that cannot be read gives none."""
    try:
        textpage = page.get_textpage()
    except pdfium.PdfiumError:
        return []
    try:
        boxes = []
        for index in range(textpage.count_chars()):
            sign = chr(pdfium_raw.FPDFText_GetUnicode(textpage, index))
            if sign.isprintable() and not sign.isspace() and sign != "\ufffd":
                try:
                    boxes.append(textpage.get_charbox(index, loose=True))
                except pdfium.PdfiumError:
                    continue  # without a box it explains nothing
        return boxes
    finally:
        textpage.close()
