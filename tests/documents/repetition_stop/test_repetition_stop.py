import random

import pytest

from velopt.bench.data import text
from velopt.documents.repetition_stop import (
    Loop,
    RepetitionGuard,
    baseline,
    optimized,
    read_until_loop,
)
from velopt.documents.repetition_stop.benchmark import SUITE, chunks, only_repeats_lost


def plain_search(whole, max_period, min_characters, min_repeats):
    """The definition, tried for every period: slow and easy to believe."""
    for period in range(1, max_period + 1):
        needed = max(min_repeats * period, min_characters)
        if needed <= len(whole):
            end = whole[-needed:]
            if all(end[i] == end[i + period] for i in range(needed - period)):
                start = len(whole) - needed
                while start and whole[start - 1] == whole[start - 1 + period]:
                    start -= 1
                return Loop(start, period)
    return None


def test_it_finds_what_a_plain_search_finds_after_every_character():
    draw = random.Random(3)
    for _ in range(150):
        limits = {
            "max_period": draw.randint(1, 12),
            "min_repeats": draw.randint(2, 4),
            "min_characters": draw.randint(4, 20),
        }
        passage = "".join(draw.choices("ab", k=draw.randint(1, 9)))
        whole = "".join(draw.choices("ab", k=draw.randint(0, 25))) + passage * 12
        guard = RepetitionGuard(**limits)
        for end in range(1, len(whole) + 1):
            found, expected = guard.feed(whole[end - 1]), plain_search(whole[:end], **limits)
            assert found == expected, (whole[:end], limits)
            if found:
                break


@pytest.mark.parametrize("size", [1, 3, 17, 999, 1000, 1001, 10**6])
def test_the_chunk_size_changes_neither_period_nor_beginning(size):
    before, passage = text(300), " and so on, and on, for ever"
    whole = before + passage * 400
    result = read_until_loop(chunks(whole, size))
    assert result.loop is not None and result.loop.period == len(passage)
    assert len(before) - len(passage) < result.loop.start <= len(before)
    assert result.text == whole[: result.loop.start + len(passage)]
    assert only_repeats_lost([baseline.read_all([whole])], [result])


def test_the_text_before_the_loop_is_kept():
    whole = "Useful beginning! " + "xyz" * 5000
    result = read_until_loop(chunks(whole))
    assert result.text == "Useful beginning! xyz"
    assert result.loop == Loop(18, 3)
    assert 418 <= result.characters_read < 430


def test_the_limits_are_exact():
    guard = RepetitionGuard(max_period=5, min_characters=20, min_repeats=3)
    assert guard.feed("." + "ab" * 9 + "a") is None  # 19 characters
    assert guard.feed("b") == Loop(1, 2)
    guard = RepetitionGuard(max_period=5, min_characters=10, min_repeats=4)
    assert guard.feed(".abcde" + "abcde" * 2 + "abcd") is None  # not yet four copies
    assert guard.feed("e") == Loop(1, 5)
    guard = RepetitionGuard(max_period=5, min_characters=10, min_repeats=2)
    assert guard.feed("abcdef" * 50) is None  # its period is 6


@pytest.mark.parametrize(
    "whole",
    [
        "",
        "-" * 399,
        "Heading\n" + "=" * 80 + "\n\n" + "- " * 100,
        "| a | b |\n" + "|---|---|\n" + "| 0 | 0 |\n" * 30,
        "".join(f"{n}. The same sentence with a counter.\n" for n in range(300)),
        "\n" * 60 + " " * 300,
        text(3000),
    ],
)
def test_legitimate_repeats_are_left_alone(whole):
    result = read_until_loop(chunks(whole))
    assert result.loop is None
    assert result.text == whole and result.characters_read == len(whole)


def test_a_loop_that_ends_before_the_limit_is_forgotten():
    guard = RepetitionGuard(min_characters=40, max_period=10)
    assert guard.feed("ab" * 19 + " but then it goes on with something else entirely.") is None
    assert guard.feed("cd" * 20) == Loop(88, 2)


def test_the_work_does_not_grow_with_the_text(monkeypatch):
    guard, sizes = RepetitionGuard(), []
    original = optimized.RepetitionGuard._find
    monkeypatch.setattr(
        optimized.RepetitionGuard,
        "_find",
        lambda self: sizes.append(len(self._tail)) or original(self),
    )
    whole = text(20_000)
    for chunk in chunks(whole, 700):
        assert guard.feed(chunk) is None
    assert max(sizes) == 4 * 1000 + 1000 and len(sizes) == len(whole) // 700 + 1
    sizes.clear()
    guard.feed(whole)  # one long chunk is many steps, each as small as before
    assert max(sizes) == 5000 and len(sizes) == -(-len(whole) // 1000)


def test_the_generator_is_closed_and_not_asked_again():
    given, closed = [], []

    def model():
        try:
            for number in range(10_000):
                given.append(number)
                yield "again "
        finally:
            closed.append(True)

    result = read_until_loop(model())
    assert closed == [True]
    assert len(given) * 6 == result.characters_read == 402


def test_other_iterables_and_errors_of_the_generator():
    assert read_until_loop(["a", "", "b"]).text == "ab"
    assert read_until_loop([]).text == ""

    def broken():
        yield "something"
        raise ConnectionError("the model went away")

    with pytest.raises(ConnectionError):
        read_until_loop(broken())


def test_once_found_the_loop_stays():
    guard = RepetitionGuard(min_characters=10)
    found = guard.feed("abababababab")
    assert found == guard.feed("something new") == guard.loop
    assert guard.characters == 12
    with pytest.raises(ValueError, match="already been used"):
        read_until_loop(["x"], guard)


@pytest.mark.parametrize(
    "limits", [{"max_period": 0}, {"min_repeats": 1}, {"min_characters": 3, "min_repeats": 4}]
)
def test_senseless_limits_are_refused(limits):
    with pytest.raises(ValueError, match="at least"):
        RepetitionGuard(**limits)


def test_the_comparison_notices_lost_text():
    texts = SUITE.datasets["small"]()
    full, kept = (variant.run(texts) for variant in SUITE.variants)
    assert only_repeats_lost(full, kept)
    wrong = optimized.GuardedText(kept[1].text[:-1], kept[1].loop, 0)
    assert not only_repeats_lost(full, [kept[0], wrong, kept[2]])
    assert not only_repeats_lost(full, [optimized.GuardedText("", None, 0), *kept[1:]])
