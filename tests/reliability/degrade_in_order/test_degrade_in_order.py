import random

import pytest

from velopt.reliability.degrade_in_order import (
    DegradeStep,
    Ladder,
    NothingLeft,
    RequestPart,
    notes_for_oldest,
    page_largest,
    stop_gathering,
)

ALL = (page_largest(50), stop_gathering(), notes_for_oldest(keep=1))
NAMES = tuple(step.name for step in ALL)


def request():
    return [
        RequestPart("question", "q" * 200, essential=True),
        RequestPart("tools", "t" * 300, gathering=True),
        RequestPart("one", "1" * 400),
        RequestPart("two", "2" * 5000),
        RequestPart("three", "3" * 400),
    ]


def texts(descent):
    return {part.name: part.text for part in descent.parts}


def test_a_request_that_fits_is_not_touched():
    for ladder in (Ladder(ALL), Ladder(ALL, capacity=10_000)):
        ladder.learn(100, 100)
        descent = ladder.start(request())
        assert list(descent.parts) == request() and descent.applied == ()


def test_one_step_for_each_refusal_without_numbers():
    descent = Ladder(ALL).start(request())
    sizes = [descent.size]
    for number in range(1, 4):
        descent.refused()
        assert descent.applied == NAMES[:number]
        sizes.append(descent.size)
    assert sizes == sorted(sizes, reverse=True) and len(set(sizes)) == 4
    assert texts(descent) == {
        "question": "q" * 200,
        "one": "[one: left out, ask for it by name]",
        "two": "[two: left out, ask for it by name]",
        "three": "3" * 400,
    }
    with pytest.raises(NothingLeft, match="page the largest, stop gathering, notes") as caught:
        descent.refused()
    assert caught.value.applied == NAMES and caught.value.size == descent.size


def test_the_first_step_pages_only_the_largest():
    descent = Ladder(ALL).start(request())
    descent.refused()
    assert texts(descent) | {"two": ""} == {part.name: part.text for part in request()} | {
        "two": ""
    }
    assert texts(descent)["two"] == "2" * 50 + "\n[two: first 50 of 5000 characters]"


def test_the_numbers_of_a_refusal_say_how_far_to_go():
    descent = Ladder(ALL, margin=0).start(request())
    # two units a character: 6300 characters are 12600 units
    descent.refused(units=12_600, capacity=2400)  # room for 1200 characters
    assert descent.applied == NAMES[:2] and descent.size <= 1200
    descent = Ladder(ALL, margin=0).start(request())
    descent.refused(units=12_600, capacity=1500)  # room for 750: one note is enough
    assert descent.applied == NAMES and descent.size <= 750
    assert texts(descent)["one"].startswith("[one: left out")
    assert texts(descent)["two"].startswith("222")


def test_a_calibrated_estimate_starts_the_steps_before_anything_is_sent():
    ladder = Ladder(ALL, capacity=2400, margin=0)
    assert ladder.start(request()).applied == ()  # nothing is known about units yet
    ladder.learn(1000, 2000)
    ladder.learn(1000, 500)  # the higher ratio counts
    descent = ladder.start(request())
    assert descent.applied == NAMES[:2] and descent.size * 2 <= 2400
    for _ in range(20):
        ladder.learn(1000, 100)  # the old ratios are forgotten
    assert ladder.start(request()).applied == ()


def test_the_consumer_has_the_last_word_about_an_estimate():
    ladder = Ladder(ALL, capacity=10)
    ladder.learn(1, 1)
    descent = ladder.start(request())  # too large by the estimate even after all steps: no error
    assert descent.applied == NAMES
    with pytest.raises(NothingLeft):
        descent.refused()
    ladder = Ladder(ALL, capacity=10**9)
    ladder.learn(1, 1)
    descent = ladder.start(request())  # fits by the estimate, and is refused nevertheless
    descent.refused()
    assert descent.applied == NAMES[:1]


def test_steps_that_change_nothing_are_passed_over():
    parts = [RequestPart("question", "q", essential=True), RequestPart("short", "s" * 60)]
    descent = Ladder(ALL).start(parts)
    with pytest.raises(NothingLeft, match="none that helped"):
        descent.refused()
    assert descent.parts == tuple(parts)
    parts.insert(1, RequestPart("older", "o" * 200))
    descent = Ladder([stop_gathering(), notes_for_oldest()]).start(parts)
    descent.refused()
    assert descent.applied == ("notes for the oldest",)


@pytest.mark.parametrize("parts", [[], [RequestPart("a", "x" * 999, essential=True)]])
def test_nothing_that_may_be_cut(parts):
    descent = Ladder(ALL).start(parts)
    with pytest.raises(NothingLeft):
        descent.refused(units=5000, capacity=10)
    assert descent.parts == tuple(parts)


def test_a_step_of_your_own_must_not_touch_what_is_essential():
    def careless(parts, fits):
        return parts[1:]

    descent = Ladder([DegradeStep("careless", careless)]).start(request())
    with pytest.raises(ValueError, match="careless"):
        descent.refused()
    assert list(descent.parts) == request()


@pytest.mark.parametrize("seed", range(30))
def test_random_requests_keep_what_matters(seed):
    pick = random.Random(seed)
    parts = [
        RequestPart(
            f"part {number}",
            "x" * pick.choice([0, 1, 30, 200, 3000]),
            essential=pick.random() < 0.2,
            gathering=pick.random() < 0.2,
        )
        for number in range(pick.randrange(12))
    ]
    capacity = pick.choice([50, 500, 5000])
    ladder = Ladder(ALL)
    descent, refusals = ladder.start(parts), 0
    try:
        while descent.size > capacity:
            before = descent.size
            told = pick.random() < 0.5
            descent.refused(**({"units": before, "capacity": capacity} if told else {}))
            refusals += 1
            assert descent.size < before
    except NothingLeft:
        assert descent.size > capacity
    assert refusals <= len(ALL) and len(set(descent.applied)) == len(descent.applied)
    assert descent.applied == tuple(name for name in NAMES if name in descent.applied)
    sent = {part.name: part for part in descent.parts}
    for part in parts:
        if part.essential:
            assert sent[part.name] == part
        elif not part.gathering:  # the result itself, or a note with its name
            assert sent[part.name].text == part.text or part.name in sent[part.name].text


def test_wrong_arguments():
    with pytest.raises(ValueError, match="size"):
        page_largest(0)
    with pytest.raises(ValueError, match="keep"):
        notes_for_oldest(-1)
    with pytest.raises(ValueError, match="name"):
        Ladder([stop_gathering(), stop_gathering()])
    for wrong in ({"capacity": 0}, {"margin": 1}, {"margin": -0.1}):
        with pytest.raises(ValueError, match="capacity"):
            Ladder(ALL, **wrong)
