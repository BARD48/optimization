import random

import pytest

from velopt.bench.data import text
from velopt.documents.broken_unit_stop import (
    Broken,
    BrokenUnitGuard,
    Limits,
    Markers,
    baseline,
    limits_from,
    read_until_broken,
)
from velopt.documents.broken_unit_stop.benchmark import (
    SUITE,
    chunks,
    lines_of,
    lost,
    only_broken_text_lost,
    page,
)

MARKERS = Markers(children={"": ["text", "table"], "table": ["row"]})
SMALL = Limits(
    growth=2, growth_floor=150, max_same_lines=3, window=80, min_ratio=0.3, max_marker=30
)
GOOD = "[[text lines=0-1]]Good.[[/text]]\n"


def judge(pieces, limits=SMALL, markers=MARKERS, place=lines_of):
    result = read_until_broken(pieces, BrokenUnitGuard(markers, limits, place))
    return result.text, result.broken


def pieces(whole, draw):
    at = 0
    while at < len(whole):
        size = draw.choice((0, 1, 1, 2, 3, 7, 40))
        yield whole[at : at + size]
        at += size


BROKEN = [
    ("[[text]]a[[/table]]", "wrong closing marker", 9),
    ("[[/text]]", "wrong closing marker", 0),
    ("[[text]]a[[row]]", "illegal nesting", 9),
    ("[[row]]", "illegal nesting", 0),
    ("[[text ]a\n", "broken marker", 0),
    ("[[te\nxt]]", "broken marker", 0),
    ("[[" + "x" * 40, "broken marker", 0),
    ("[[two words", "broken marker", 0),
    ("[[?]]", "broken marker", 0),
    ("[[[text]]", "broken marker", 0),
    ("stray", "text outside units", 0),
    ("  [", "text outside units", 2),
    ("[[text]]open", "unit left open", 12),
    ("[[text]]open[[/te", "broken marker", 12),
    ("[[text lines=0-1]]x[[/text]]", "same ground again", 0),
    ("[[text lines=5-4]]x[[/text]]", "impossible place", 0),
    ("[[text lines=a-4]]x[[/text]]", "impossible place", 0),
    ("[[text]]" + "Sorry, no.\n\n" * 4 + "[[/text]]", "same line again", 8 + 3 * 12 + 10),
    ("[[text]]" + "1. ok\n2. ok\n3. ok\n4. ok[[/text]]", "same line again", 8 + 3 * 6 + 5),
    ("[[text]]" + "the end " * 20 + "[[/text]]", "text compresses too well", 8 + 79),
    ("[[text]]" + text(80) + "[[/text]]", "record too large", 150),
]


@pytest.mark.parametrize(("tail", "reason", "position"), BROKEN)
def test_each_rule_and_the_cut(tail, reason, position):
    whole = GOOD + tail
    kept, broken = judge([whole])
    assert (broken.reason, broken.position) == (reason, len(GOOD) + position)
    assert broken.unit == len(GOOD) + (position if tail.startswith((" ", "s")) else 0)
    assert kept == whole[: broken.unit]
    assert judge(list(whole)) == (kept, broken)


def soup(draw):
    """Markers and scraps in any order: broken mostly in its structure."""
    atoms = ["[", "]", "[[", "]]", "/", "text", "row", " ", "\n", "a", "lines=1-2", "ok.\n"]
    atoms += ["[[text lines=1-2]]", "[[text]]", "[[/text]]", "[[table]]", "[[row]]"]
    atoms += ["[[/row]]", "[[/table]]"]
    return "".join(draw.choices(atoms, k=draw.randint(0, 40)))


def document(draw):
    """Well formed units whose running text may break a rule of content, now and then cut."""
    bits = ["a ", "ok.\n", "the end ", "1\n", "b", "\n", "[", "]]", "z" * 30]
    units = "".join(
        "[[text]]" + "".join(draw.choices(bits, k=draw.randint(0, 3) ** 3)) + "[[/text]]"
        for _ in range(draw.randint(1, 5))
    )
    return units if draw.random() < 0.8 else units[: draw.randrange(len(units))]


@pytest.mark.parametrize("make", [soup, document])
def test_the_answer_does_not_depend_on_the_chunks(make):
    draw = random.Random(5)
    reasons = set()
    for number in range(600):
        whole = make(draw)
        limits = Limits(
            growth=1,
            growth_floor=20 if number % 2 else 10**6,
            max_same_lines=2,
            window=16,
            min_ratio=0.9,
            max_marker=20,
        )
        expected = judge([whole], limits)
        for _ in range(3):
            assert judge(pieces(whole, draw), limits) == expected, whole
        reasons.add(expected[1] and expected[1].reason)
    wanted = {
        soup: {"wrong closing marker", "illegal nesting", "broken marker", "same ground again"},
        document: {"record too large", "same line again", "text compresses too well"},
    }
    assert reasons >= wanted[make] | {None, "unit left open"}


def test_loose_limits_and_random_chunks_on_long_broken_pages():
    draw = random.Random(8)
    for seed in range(5):
        whole = lost(page(30, seed), 8000)
        expected = judge([whole], Limits(), Markers())
        assert expected[1] is not None
        assert judge(pieces(whole, draw), Limits(), Markers()) == expected


def test_a_unit_or_marker_still_arriving_is_not_broken():
    whole = page(12)
    guard = BrokenUnitGuard(MARKERS, place=lines_of)
    for character in whole:
        assert guard.feed(character) is None
    assert guard.finish() is None and guard.units == 12


def test_every_early_end_keeps_only_whole_units():
    whole = page(12)
    ends = {0} | {at + 1 for at in range(len(whole)) if whole[: at + 1].endswith("]]")}
    for stop in range(len(whole) + 1):
        kept, broken = judge([whole[:stop]], Limits())
        if broken is None:
            assert kept == whole[:stop] and judge([kept], Limits())[1] is None
        else:
            assert judge([kept], Limits())[1] is None
            assert broken.unit == len(kept) and (kept.rstrip() == "" or len(kept.rstrip()) in ends)


def test_long_tables_and_uniform_lists_are_not_cut():
    table = "[[table]]" + "".join(f"[[row]]item | {n}[[/row]]" for n in range(3000)) + "[[/table]]"
    listed = "".join(f"[[text lines={n}-{n + 1}]]- yes[[/text]]\n" for n in range(2000))
    for whole in (table, listed):
        assert judge(chunks(whole, 50), Limits()) == (whole, None)


def test_derived_limits_accept_their_samples_and_catch_what_is_far_from_them():
    lists = "[[text lines=0-30]]" + "".join(f"Item {n} is here.\n" for n in range(30)) + "[[/text]]"
    samples = [page(40, seed) for seed in range(3)] + [lists]
    assert judge([lists], Limits(), Markers())[1].reason == "same line again"
    limits = limits_from(samples, MARKERS, place=lines_of)
    assert limits.max_same_lines == 60
    for sample in samples:
        assert judge(chunks(sample), limits) == (sample, None)
    assert judge([lost(page(40), 30_000)], limits)[1] is not None
    with pytest.raises(ValueError, match="not sound"):
        limits_from(["[[text]]"], MARKERS)
    with pytest.raises(ValueError, match="one sample"):
        limits_from([], MARKERS)
    with pytest.raises(ValueError, match="margin"):
        limits_from(samples, margin=0.5)


def test_boxes_and_siblings():
    def box(name, attributes):
        return tuple(map(int, attributes.split(","))) if attributes else None

    def cell(x0, y0, x1, y1):
        return f"[[text {x0},{y0},{x1},{y1}]]a[[/text]]"

    side_by_side = cell(0, 0, 10, 10) + cell(10, 0, 20, 10) + cell(0, 10, 10, 20)
    assert judge([side_by_side + cell(5, 0, 15, 10)], place=box)[1] is None  # half is allowed
    assert judge([side_by_side + cell(4, 0, 14, 10)], place=box)[1].reason == "same ground again"
    assert judge([cell(0, 0, 50, 900) + cell(0, 800, 40, 850)], place=box)[1] is not None
    # rows are compared with the rows of their own table only
    table = "[[table 0,0,9,9]][[row 0,0,9,9]][[/row]][[/table]]"
    other = table.replace("table 0,0,9,9", "table 0,20,9,29")
    assert judge([table + other], place=box)[1] is None


def test_the_generator_is_closed_and_not_asked_again():
    given, closed = [], []

    def model():
        try:
            yield GOOD
            for number in range(10_000):
                given.append(number)
                yield "stray "
        finally:
            closed.append(True)

    kept, broken = judge(model())
    assert (kept, closed, given) == (GOOD, [True], [0])
    assert broken == Broken("text outside units", len(GOOD), len(GOOD))


def test_what_is_held_back_is_bounded():
    guard = BrokenUnitGuard(limits=Limits())
    for chunk in chunks("[[table]]" + "[[row]]x[[/row]]" * 2000, 7):
        guard.feed(chunk)
        assert len(guard._held) < 200 and all(len(u.tail) <= 2000 for u in guard._open)


def test_other_markers_outside_text_and_misuse():
    markers = Markers(start="<", end=">", slash="!", text_outside=True)
    assert judge(["before <a>x<!a> after"], markers=markers, place=None)[1] is None
    guard = BrokenUnitGuard()
    assert guard.finish() is None and guard.finish() is None
    with pytest.raises(ValueError, match="finished"):
        guard.feed("x")
    used = BrokenUnitGuard()
    used.feed("x")
    with pytest.raises(ValueError, match="already been used"):
        read_until_broken([], used)
    for wrong in ({"window": 3}, {"growth": 0.5}, {"max_overlap": 2}, {"max_marker": 0}):
        with pytest.raises(ValueError, match="out of range"):
            Limits(**wrong)
    with pytest.raises(ValueError, match="line ends"):
        Markers(start="")

    def broken_stream():
        yield GOOD
        raise ConnectionError("gone")

    with pytest.raises(ConnectionError):
        judge(broken_stream())


def test_the_comparison_notices_lost_text():
    texts = SUITE.datasets["small"]()
    full, kept = (variant.run(texts) for variant in SUITE.variants)
    assert only_broken_text_lost(full, kept)
    assert not only_broken_text_lost(full, full)
    assert not only_broken_text_lost(full, [kept[0], kept[1], baseline.read_all([""])])
