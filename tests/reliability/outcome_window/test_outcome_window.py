import random
import threading

import pytest

from velopt.reliability.outcome_window import Health, OutcomeWindow
from velopt.reliability.outcome_window.baseline import TotalCounters


def recounted(outcomes, size, minimum, fail_at, recover_at):
    """The contract written the slow way: look at the last ``size`` outcomes every time."""
    health, changes = Health.HEALTHY, []
    for end in range(1, len(outcomes) + 1):
        last = outcomes[max(0, end - size) : end]
        share = last.count(False) / len(last)
        new = health
        if len(last) >= minimum:
            if health is Health.HEALTHY and share >= fail_at:
                new = Health.FAILING
            elif health is Health.FAILING and share <= recover_at:
                new = Health.HEALTHY
        changes.append(new if new is not health else None)
        health = new
    return changes


@pytest.mark.parametrize("seed", range(20))
def test_every_answer_equals_a_recount_of_the_window(seed):
    pick = random.Random(seed)
    size = pick.randint(1, 30)
    minimum = pick.randint(1, size)
    recover_at, fail_at = sorted(pick.sample([0, 0.1, 0.2, 0.25, 0.5, 0.75, 1], 2))
    outcomes = []
    while len(outcomes) < 600:
        good = pick.choice([0.02, 0.5, 0.98])
        outcomes += [pick.random() < good for _ in range(pick.randint(1, 60))]
    window = OutcomeWindow(size, minimum=minimum, fail_at=fail_at, recover_at=recover_at)
    expected = recounted(outcomes, size, minimum, fail_at, recover_at)
    assert [window.record(ok) for ok in outcomes] == expected
    state = window.state()
    assert state.seen == min(size, len(outcomes))
    assert state.failures == outcomes[-size:].count(False)
    assert state.changes == sum(change is not None for change in expected)


def test_one_failure_changes_nothing_and_a_minimum_is_awaited():
    window = OutcomeWindow(10, minimum=4)
    assert [window.record(False) for _ in range(3)] == [None] * 3
    assert window.health is Health.HEALTHY
    assert window.record(False) is Health.FAILING
    steady = OutcomeWindow(10, minimum=4)
    assert all(steady.record(n != 5) is None for n in range(50))


def test_between_the_thresholds_the_status_stays():
    window = OutcomeWindow(10, minimum=1, fail_at=0.6, recover_at=0.2)
    for ok in [False] * 6 + [True] * 4:
        window.record(ok)
    assert window.health is Health.FAILING
    # Alternating outcomes keep the share near one half: a single threshold would flip each time.
    before = window.state().changes
    for number in range(100):
        window.record(number % 2 == 0)
    assert window.state().changes == before


def test_an_outage_after_a_long_good_past_is_noticed_only_by_the_window():
    window, totals = OutcomeWindow(20, minimum=5), TotalCounters()
    for ok in [True] * 5000 + [False] * 100:
        window.record(ok)
        totals.record(ok)
    assert window.health is Health.FAILING and totals.health is Health.HEALTHY


def test_empty_window_and_reset():
    window = OutcomeWindow(3, minimum=1)
    assert window.state().failure_share == 0.0 and window.state().seen == 0
    window.record(False)
    assert window.state().failure_share == 1.0
    window.reset()
    state = window.state()
    assert (state.health, state.seen, state.failures, state.changes) == (Health.HEALTHY, 0, 0, 1)
    assert window.record(True) is None


def test_each_change_is_told_to_exactly_one_of_many_threads():
    window = OutcomeWindow(100, minimum=100, fail_at=1.0, recover_at=0.0)
    told, barrier = [], threading.Barrier(8)

    def work(ok, count):
        barrier.wait(10)
        for _ in range(count):
            change = window.record(ok)
            if change:
                told.append(change)

    for ok in (False, True, False):
        threads = [threading.Thread(target=work, args=(ok, 200)) for _ in range(8)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(10)
            assert not thread.is_alive()
    assert told == [Health.FAILING, Health.HEALTHY, Health.FAILING]
    assert window.state().changes == 3 and window.state().failures == 100


@pytest.mark.parametrize(
    "options",
    [
        {"size": 0},
        {"size": 5, "minimum": 6},
        {"minimum": 0},
        {"fail_at": 0.2, "recover_at": 0.2},
        {"fail_at": 1.1},
        {"recover_at": -0.1},
    ],
)
def test_impossible_settings_are_refused(options):
    with pytest.raises(ValueError):
        OutcomeWindow(**options)
