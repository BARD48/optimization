import asyncio
import random

import pytest

from velopt.reliability.continue_from_partial import OutputPart, continue_output, joint_overlap
from velopt.reliability.continue_from_partial.benchmark import SUITE

TEXT = "".join(f"{number * 7919 % 1000:03d}," for number in range(200))


class Producer:
    """Writes TEXT, stopping after the given sizes, and repeats some of the beginning."""

    def __init__(self, sizes, repeat=0):
        self.sizes, self.repeat, self.beginnings = list(sizes), repeat, []

    def __call__(self, beginning):
        self.beginnings.append(beginning)
        start = max(0, len(beginning) - self.repeat)
        end = start + self.sizes.pop(0) if self.sizes else len(TEXT)
        text = TEXT[start:end]
        return OutputPart(text, end >= len(TEXT), {"units": len(text), "calls": 1})


def test_an_output_without_interruption_is_passed_on_as_it_is():
    producer = Producer([])
    result = continue_output(producer, can_continue=True)
    assert (result.text, result.complete, result.parts, result.error) == (TEXT, True, 1, None)
    assert producer.beginnings == [""] and result.usage == {"units": len(TEXT), "calls": 1}


@pytest.mark.parametrize("repeat", [0, 12, 40])
def test_the_joined_parts_are_the_whole_output(repeat):
    pick = random.Random(repeat)
    for _ in range(50):
        sizes = [pick.randint(41, 200) for _ in range(3)]
        producer = Producer(sizes, repeat)
        result = continue_output(producer, can_continue=True)
        assert (result.text, result.complete) == (TEXT, True)
        # Each call got everything that had been delivered, and usage counts repeated text too.
        assert all(TEXT.startswith(beginning) for beginning in producer.beginnings)
        assert result.usage == {
            "units": len(TEXT) + repeat * (result.parts - 1),
            "calls": result.parts,
        }


def test_a_producer_that_cannot_continue_is_called_once_and_the_result_is_marked():
    producer = Producer([50])
    result = continue_output(producer, can_continue=False)
    assert producer.beginnings == [""]
    assert (result.text, result.complete, result.parts) == (TEXT[:50], False, 1)


@pytest.mark.parametrize("most", [0, 1, 4])
def test_the_number_of_continuations_is_bounded(most):
    producer = Producer([10] * 50)
    result = continue_output(producer, can_continue=True, max_continuations=most)
    assert len(producer.beginnings) == result.parts == most + 1
    assert result.text == TEXT[: 10 * (most + 1)] and not result.complete


def test_a_producer_that_delivers_nothing_ends_too():
    calls = []
    result = continue_output(
        lambda beginning: calls.append(beginning) or OutputPart("", False), can_continue=True
    )
    assert calls == ["", "", "", ""] and (result.text, result.complete) == ("", False)


def test_an_error_of_the_first_call_passes_and_a_later_one_keeps_the_text():
    def broken(beginning):
        raise ConnectionError("down")

    with pytest.raises(ConnectionError):
        continue_output(broken, can_continue=True)

    def broken_later(beginning):
        if beginning:
            raise ConnectionError("down")
        return OutputPart("half", False, {"units": 4})

    result = continue_output(broken_later, can_continue=True)
    assert (result.text, result.complete, result.parts) == ("half", False, 1)
    assert isinstance(result.error, ConnectionError) and result.usage == {"units": 4}


def test_a_cancellation_is_not_swallowed():
    def cancelled(beginning):
        if beginning:
            raise asyncio.CancelledError
        return OutputPart("half", False)

    with pytest.raises(asyncio.CancelledError):
        continue_output(cancelled, can_continue=True)


def test_the_longest_overlap_is_found():
    assert joint_overlap("one two three", "two three four", shortest=5) == len("two three")
    assert joint_overlap("abcabcabc", "abcabcabcd", shortest=3) == 9  # not 3 or 6
    assert joint_overlap("abcabcabc", "abcabcabcd", shortest=3, longest=7) == 6
    assert joint_overlap("same text", "same text", shortest=4) == 9
    assert joint_overlap("", "text") == joint_overlap("text", "") == 0


def test_a_short_coincidence_is_kept():
    assert joint_overlap("the total is 10", "0 pages") == 0
    parts = iter([OutputPart("the total is 10", False), OutputPart("0 pages", True)])
    result = continue_output(lambda beginning: next(parts), can_continue=True)
    assert result.text == "the total is 100 pages"


def test_the_overlap_agrees_with_a_slow_search():
    pick = random.Random(4)
    for _ in range(2000):
        before = "".join(pick.choices("ab", k=pick.randint(0, 12)))
        after = "".join(pick.choices("ab", k=pick.randint(0, 12)))
        shortest, longest = sorted((pick.randint(1, 6), pick.randint(1, 12)))
        found = [
            size
            for size in range(shortest, longest + 1)
            if size <= min(len(before), len(after)) and before[-size:] == after[:size]
        ]
        expected = max(found, default=0)
        assert joint_overlap(before, after, shortest=shortest, longest=longest) == expected


@pytest.mark.parametrize(
    "options",
    [
        {"max_continuations": -1},
        {"shortest_overlap": 0},
        {"shortest_overlap": 20, "longest_overlap": 19},
    ],
)
def test_wrong_limits_are_refused_before_anything_is_produced(options):
    with pytest.raises(ValueError, match=r"max_continuations|overlap"):
        continue_output(lambda beginning: pytest.fail("called"), can_continue=True, **options)


def test_the_benchmark_shows_less_produced():
    tasks = SUITE.datasets["small"]()
    expected, result = (variant.run(tasks) for variant in SUITE.variants)
    assert SUITE.equivalent(expected, result) and all(output.complete for output in result)
    assert SUITE.observe(result)["words_produced"] < SUITE.observe(expected)["words_produced"]
