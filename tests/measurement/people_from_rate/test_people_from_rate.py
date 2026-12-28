import math

import pytest

from velopt.measurement import VoidEstimate, people_per_unit
from velopt.measurement.people_from_rate.example import SERVICE, SLOTS, simulate

GOOD = {"saturated": True, "within_latency_limit": True}


def test_rate_times_cycle_times_efficiency_with_the_range_of_the_pauses():
    found = people_per_unit(10, 2, pauses=[3, 8, 28], efficiency=0.5, **GOOD)
    assert (found.people, found.low, found.high) == (50, 25, 150)
    assert found.pause_seconds == 8 and not found.pause_assumed and not found.lower_bound
    assert "recorded" in str(found) and "at least" not in str(found)


def test_an_unsaturated_rate_is_a_lower_bound_and_a_guessed_pause_is_marked():
    found = people_per_unit(
        10, 2, assumed_pause=8, efficiency=1, saturated=False, within_latency_limit=True
    )
    assert found.people == 100 and found.lower_bound and found.pause_assumed
    assert str(found).startswith("at least") and "assumed" in str(found)


def test_a_broken_latency_limit_voids_the_figure():
    found = people_per_unit(10, 2, pauses=[5], saturated=True, within_latency_limit=False)
    assert found.void and found.people is None and found.low is None and "void" in str(found)
    with pytest.raises(VoidEstimate):
        found.units_for(10)


def test_units_are_rounded_up():
    found = people_per_unit(1, 0, pauses=[10, 100], efficiency=1, **GOOD)
    assert found.people == 55 and found.units_for(56) == 2 and found.units_for(55) == 1
    assert found.units_for(0) == 0 and found.units_for(100, cautious=True) == 10
    with pytest.raises(ValueError):
        found.units_for(-1)


@pytest.mark.parametrize(
    "arguments",
    [
        {"sustained_rate": 0},
        {"sustained_rate": math.inf},
        {"answer_seconds": -1},
        {"efficiency": 0},
        {"efficiency": 1.1},
        {"pauses": [1, -1]},
        {"pauses": [], "assumed_pause": None},
        {"pauses": [math.nan]},
    ],
)
def test_impossible_numbers_are_refused(arguments):
    values = {"sustained_rate": 1.0, "answer_seconds": 1.0, "pauses": [1.0], **GOOD, **arguments}
    with pytest.raises(ValueError):
        people_per_unit(**values)


def test_the_figure_holds_in_a_closed_loop_simulation():
    pause = 10.0
    capacity = simulate(3 * SLOTS, 0.0, seconds=200).rate
    assert capacity == pytest.approx(SLOTS / SERVICE, rel=0.02)
    found = people_per_unit(capacity, SERVICE, pauses=[pause], efficiency=1, **GOOD)
    people = round(found.people)
    below = simulate(round(0.8 * people), pause, seconds=200)
    above = simulate(round(1.5 * people), pause, seconds=200)
    assert below.answer == pytest.approx(SERVICE, rel=0.2) and below.rate < 0.9 * capacity
    assert above.answer > 3 * SERVICE and above.rate == pytest.approx(capacity, rel=0.05)
    # The clients of the load test are no measure of people: they leave the server idle.
    assert simulate(3 * SLOTS, pause, seconds=200).rate < 0.2 * capacity
