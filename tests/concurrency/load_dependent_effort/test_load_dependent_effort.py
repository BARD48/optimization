import threading

import pytest

from velopt.concurrency.load_dependent_effort import EffortGovernor, Mark, baseline

LEVELS = ["a", "b", "c", "d"]
MARKS = [Mark(0.5, 0.3), Mark(0.8, 0.6)]


class Gauge:
    value = 0.0

    def __call__(self):
        return self.value


def governor(**options):
    gauge = Gauge()
    return gauge, EffortGovernor(LEVELS, MARKS, load=gauge, **options)


def test_below_the_marks_it_answers_as_the_baseline_does():
    _, made = governor()
    for level in LEVELS:
        assert made.choose(level) == baseline.FixedEffort().choose(level)


def test_each_mark_lowers_by_one_step_and_has_its_own_way_back():
    gauge, made = governor()
    seen = []
    for gauge.value in (0.5, 0.45, 0.85, 0.7, 0.59, 0.31, 0.29):
        seen.append(made.choose("d").reduced_by)
    assert seen == [1, 1, 2, 2, 1, 1, 0]


def test_a_jump_passes_several_marks_at_once():
    gauge, made = governor()
    gauge.value = 5.0
    assert made.choose("d").level == "b"
    gauge.value = 0.0
    assert made.choose("d").level == "d"


def test_floor_and_a_request_below_it():
    gauge, made = governor(floor="c")
    gauge.value = 1.0
    assert made.choose("d").level == "c"
    low = made.choose("a")
    assert (low.level, low.reduced_by) == ("a", 0)


def test_the_cheapest_level_is_the_natural_floor():
    gauge, made = governor()
    gauge.value = 1.0
    assert made.choose("b").level == "a"
    assert made.choose("b").reduced_by == 1


def test_an_explicit_choice_is_kept_and_earlier_answers_do_not_change():
    gauge, made = governor()
    before = made.choose("d")
    gauge.value = 1.0
    assert made.choose("d", explicit=True).level == "d"
    assert made.steps == 2
    assert before.level == "d"


def test_a_step_is_held_for_a_minimum_time():
    now = [0.0]
    gauge, made = governor(hold=10.0, clock=lambda: now[0])
    gauge.value = 0.6
    made.choose("d")
    gauge.value = 0.0
    now[0] = 9.9
    assert made.choose("d").reduced_by == 1
    now[0] = 10.0
    assert made.choose("d").reduced_by == 0


def test_equal_marks_still_answer():
    gauge = Gauge()
    made = EffortGovernor(LEVELS, [Mark(0.5, 0.5)], load=gauge)
    gauge.value = 0.5
    assert made.choose("d").reduced_by == 1
    gauge.value = 0.49
    assert made.choose("d").reduced_by == 0


@pytest.mark.parametrize(
    ("levels", "marks", "options"),
    [
        (["a"], MARKS, {}),
        (["a", "a"], MARKS, {}),
        (LEVELS, [], {}),
        (LEVELS, [Mark(0.8, 0.6), Mark(0.5, 0.3)], {}),
        (LEVELS, MARKS, {"floor": "z"}),
        (LEVELS, MARKS, {"hold": -1}),
    ],
)
def test_wrong_setup_is_refused(levels, marks, options):
    with pytest.raises(ValueError):
        EffortGovernor(levels, marks, load=lambda: 0.0, **options)


def test_wrong_marks_levels_and_readings():
    with pytest.raises(ValueError):
        Mark(0.5, 0.6)
    with pytest.raises(ValueError):
        Mark(float("nan"), 0.1)
    gauge, made = governor()
    with pytest.raises(ValueError, match="not a level"):
        made.choose("z")
    gauge.value = float("nan")
    with pytest.raises(ValueError, match="not a number"):
        made.choose("d")


def test_concurrent_callers_leave_a_consistent_state():
    gauge, made = governor()
    gauge.value = 0.9
    answers = []

    def ask():
        answers.extend(made.choose("d").reduced_by for _ in range(100))

    threads = [threading.Thread(target=ask) for _ in range(4)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(5)
    assert answers == [2] * 400 and made.steps == 2
