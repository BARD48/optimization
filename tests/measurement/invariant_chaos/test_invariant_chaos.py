import itertools

import pytest

from velopt.measurement.invariant_chaos import ChaosStep, replay_steps, run_chaos
from velopt.measurement.invariant_chaos.baseline import run_known_cases
from velopt.measurement.invariant_chaos.benchmark import (
    FAULTS,
    INVARIANTS,
    KNOWN_CASES,
    MISTAKES,
    OPERATIONS,
    SmallStore,
    search,
)

ACTIONS = {**OPERATIONS, **FAULTS}
HOLDS = INVARIANTS["nothing confirmed is lost"]


def fails(mistake, steps):
    store = SmallStore(mistake)
    for step in steps:
        replay_steps(store, ACTIONS, [step])
        if not HOLDS(store):
            return True
    return False


def test_a_correct_store_passes_all_runs():
    report = search(None, runs=60)
    assert report.failure is None and report.complete
    assert (report.runs, report.steps) == (60, 60 * 50)


@pytest.mark.parametrize("mistake", MISTAKES)
def test_known_cases_pass_and_random_steps_find_the_mistake(mistake):
    assert not run_known_cases(lambda: SmallStore(mistake), ACTIONS, INVARIANTS, KNOWN_CASES)
    failure = search(mistake).failure
    assert failure is not None and failure.repeatable
    assert failure.broken == "nothing confirmed is lost" and failure.error == "does not hold"
    assert failure.found_with == 50


@pytest.mark.parametrize("seed", range(0, 60, 6))
@pytest.mark.parametrize(
    ("mistake", "shortest"),
    [
        ("forgets deletes", ["put", "compact", "delete", "crash"]),
        ("keeps the first value", ["put", "put", "compact", "crash"]),
        ("recovers only once", ["put", "crash", "crash"]),
    ],
)
def test_the_shortened_sequence_fails_and_no_step_can_go(mistake, shortest, seed):
    failure = search(mistake, seed=seed).failure
    assert fails(mistake, failure.steps)
    for place in range(len(failure.steps)):
        assert not fails(mistake, failure.steps[:place] + failure.steps[place + 1 :])
    assert len(failure.steps) >= len(shortest)
    if len(failure.steps) == len(shortest):
        assert [step.name for step in failure.steps] == shortest


@pytest.mark.parametrize("mistake", MISTAKES)
def test_the_reported_seed_finds_the_same_failure_at_once(mistake):
    first = search(mistake, seed=300)
    again = search(mistake, seed=first.failure.seed, runs=1)
    assert again.failure == first.failure and again.runs == 1
    assert search(mistake, seed=300) == first
    assert str(first.failure).endswith(f"(seed {first.failure.seed})")


def counting():
    """A system that only remembers what was done to it."""
    return (
        list,
        {"a": lambda log, pick: log.append(("a", pick.random())), "b": lambda log, pick: None},
        {"f": lambda log, pick: log.append(("f", pick.random()))},
    )


def test_invariants_are_checked_after_each_step_and_at_end_once():
    checks, ends = [], []
    report = run_chaos(
        *counting(),
        {"always": lambda log: checks.append(len(log))},  # None is not False
        at_end={"last": lambda log: ends.append(len(log)) or True},
        runs=3,
        steps=7,
    )
    assert report.failure is None and len(checks) == 21 and len(ends) == 3


def test_a_promise_for_the_end_alone_is_shortened_too():
    report = run_chaos(*counting(), {}, at_end={"no more than two": lambda log: len(log) <= 2})
    assert len(report.failure.steps) == 3 and report.failure.broken == "no more than two"


def test_an_action_or_an_invariant_that_raises_has_failed():
    def explode(log, pick):
        if len(log) >= 2:
            raise KeyError("third")
        log.append(1)

    def fussy(log):
        assert len(log) < 2, "too long"

    report = run_chaos(list, {"explode": explode}, {}, {"fine": lambda log: True})
    assert (report.failure.broken, report.failure.error) == ("explode", "KeyError: 'third'")
    assert len(report.failure.steps) == 3
    report = run_chaos(list, {"explode": explode}, {}, {"fussy": fussy})
    assert report.failure.broken == "fussy" and "too long" in report.failure.error
    assert len(report.failure.steps) == 2


def test_shortening_does_not_slip_to_another_failure():
    begin = {}
    actions = {
        name: lambda log, pick, name=name: log.append((name, pick.random())) for name in "ab"
    }
    invariants = {
        # Broken by every sequence without the first step of the one that was found.
        "begins as found": lambda log: begin.setdefault("first", log[0]) == log[0],
        "few": lambda log: sum(name == "a" for name, _ in log) < 4,
    }
    failure = run_chaos(list, actions, {}, invariants, seed=2, steps=20).failure
    log = []
    replay_steps(log, actions, failure.steps)
    assert failure.broken == "few" and log[0] == begin["first"]
    assert sum(name == "a" for name, _ in log) == 4 and all(name == "a" for name, _ in log[1:])


def test_a_failure_that_does_not_repeat_is_reported_as_such():
    calls = itertools.count(1)
    report = run_chaos(
        list,
        {"a": lambda log, pick: log.append(1)},
        {},
        {"global": lambda log: next(calls) != 30},
        steps=20,
    )
    failure = report.failure
    assert not failure.repeatable and len(failure.steps) == 10 and report.runs == 2


def test_every_system_is_closed():
    open_systems = set()

    def make():
        store = SmallStore(MISTAKES[0])
        open_systems.add(store)
        return store

    report = run_chaos(make, OPERATIONS, FAULTS, INVARIANTS, close=open_systems.remove)
    assert report.failure is not None and not open_systems

    def interrupt(store, pick):
        raise KeyboardInterrupt

    with pytest.raises(KeyboardInterrupt):
        run_chaos(make, {"stop": interrupt}, {}, INVARIANTS, close=open_systems.remove)
    assert not open_systems


def test_the_share_of_faults():
    def share(fault_share):
        names = []
        run_chaos(
            list,
            {"a": lambda log, pick: names.append("a")},
            {"f": lambda log, pick: names.append("f")},
            {"fine": lambda log: True},
            fault_share=fault_share,
        )
        return names.count("f") / len(names)

    assert share(0.0) == 0.0 and share(1.0) == 1.0 and 0.27 < share(0.3) < 0.33


def test_the_time_is_limited_while_searching_and_while_shortening():
    now = [0.0]

    def slow(log, pick):
        now[0] += 1.0
        log.append(1)

    def play(holds, seconds):
        now[0] = 0.0
        return run_chaos(
            list,
            {"slow": slow},
            {},
            {"holds": holds},
            steps=10,
            max_seconds=seconds,
            clock=lambda: now[0],
        )

    report = play(lambda log: True, 25)
    assert (report.runs, report.steps, report.complete) == (2, 25, False)
    report = play(lambda log: len(log) < 8, 20)  # found after 8 seconds, repeated after 16
    assert report.failure is not None and len(report.failure.steps) == 8 and report.steps == 20


def test_the_number_of_replays_is_limited():
    made = []

    def make():
        made.append(1)
        return SmallStore(MISTAKES[0])

    for limit in (0, 1, 5):
        made.clear()
        report = run_chaos(make, OPERATIONS, FAULTS, INVARIANTS, max_shrinks=limit)
        assert len(made) == report.runs + limit and report.failure.repeatable


def test_steps_repeat_their_random_numbers():
    log = []
    actions = {"draw": lambda log, pick: log.append(pick.random())}
    replay_steps(log, actions, [("draw", 5), ChaosStep("draw", 5), ("draw", 6)])
    assert log[0] == log[1] != log[2]


@pytest.mark.parametrize(
    ("change", "reason"),
    [
        ({"operations": {}}, "at least one operation"),
        ({"invariants": {}}, "one invariant"),
        ({"faults": OPERATIONS}, "same name"),
        ({"runs": 0}, "above 0"),
        ({"steps": 0}, "above 0"),
        ({"max_seconds": 0}, "above 0"),
        ({"max_shrinks": -1}, "not below"),
        ({"fault_share": 1.1}, "between 0 and 1"),
    ],
)
def test_impossible_arguments_are_refused(change, reason):
    arguments = {
        "make": SmallStore,
        "operations": OPERATIONS,
        "faults": FAULTS,
        "invariants": INVARIANTS,
    }
    with pytest.raises(ValueError, match=reason):
        run_chaos(**{**arguments, **change})
