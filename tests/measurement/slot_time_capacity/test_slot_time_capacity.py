import math
import random

import pytest

from velopt.measurement.slot_time_capacity import HeldSlots, capacity_from_slots
from velopt.measurement.slot_time_capacity.baseline import capacity_from_latency
from velopt.measurement.slot_time_capacity.benchmark import SUITE, simulate


def requests(seed, count=1500, **means):
    """Each request holds the resources one after the other, with time elsewhere in between."""
    pick = random.Random(seed)
    return [
        [
            step
            for name, mean in means.items()
            for step in ((name, mean * pick.uniform(0.5, 1.5)), (None, pick.uniform(0, 0.2)))
        ]
        for _ in range(count)
    ]


@pytest.mark.parametrize("slots", [1, 3, 8])
def test_the_ceiling_is_the_throughput_when_saturated(slots):
    work = requests(slots, db=0.02)
    _, _, records = simulate(work, {"db": slots}, clients=1)
    found = capacity_from_slots(records, {"db": slots})
    saturated, _, _ = simulate(work, {"db": slots}, clients=150)
    assert saturated == pytest.approx(found.per_second, rel=0.05)


@pytest.mark.parametrize(
    ("slots", "limiting"),
    [
        ({"db": 2, "model": 4}, "db"),
        ({"db": 8, "model": 4}, "model"),
        ({"db": 9, "model": 1}, "model"),
    ],
)
def test_the_smallest_of_several_ceilings_is_named(slots, limiting):
    work = requests(5, db=0.02, model=0.03)
    _, _, records = simulate(work, slots, clients=1)
    found = capacity_from_slots(records, slots)
    assert found.limiting == limiting and found.per_second == min(found.ceilings.values())
    assert set(found.ceilings) == {"db", "model"}
    saturated, _, _ = simulate(work, slots, clients=200)
    assert saturated == pytest.approx(found.per_second, rel=0.05)


def test_time_without_a_slot_does_not_change_the_ceiling():
    fast, slow = ([[("db", 0.01), (None, rest)]] * 50 for rest in (0.0, 1.0))
    found = []
    for work in (fast, slow):
        _, latencies, records = simulate(work, {"db": 2}, clients=1)
        found.append((capacity_from_slots(records, {"db": 2}).per_second, latencies))
    assert found[0][0] == found[1][0] == pytest.approx(200)
    assert capacity_from_latency(found[0][1], 2) == pytest.approx(200)
    assert capacity_from_latency(found[1][1], 2) < 2


def test_waiting_for_a_slot_is_not_holding_it():
    work = [[("db", 0.01)]] * 100
    _, latencies, records = simulate(work, {"db": 1}, clients=50)
    assert max(latencies) > 0.4
    assert capacity_from_slots(records, {"db": 1}).per_second == pytest.approx(100)


def test_the_warm_up_is_left_out():
    cold = [HeldSlots(100 + n / 10, {"db": 1.0}) for n in range(50)]
    warm = [HeldSlots(105 + n / 10, {"db": 0.1}) for n in range(50)]
    found = capacity_from_slots(cold + warm, {"db": 1}, warmup=5)
    assert found.requests == 50 and found.per_second == pytest.approx(10)
    assert capacity_from_slots(warm + cold, {"db": 1}, warmup=5).requests == 50


def test_requests_that_hold_nothing_count():
    records = [HeldSlots(n, {"db": 0.1} if n % 2 else {}) for n in range(100)]
    found = capacity_from_slots(records, {"db": 1, "unused": 3})
    assert found.per_second == pytest.approx(20) and found.held == {"db": pytest.approx(0.05)}


def test_no_answer_without_evidence():
    few = capacity_from_slots([HeldSlots(0, {"db": 1.0})] * 29, {"db": 1})
    assert few.per_second is None and "29 requests" in few.reason
    assert capacity_from_slots([], {}).per_second is None
    idle = capacity_from_slots([HeldSlots(0, {"db": 0.0})] * 30, {"db": 1})
    assert idle.per_second is None and "no request held" in idle.reason


def test_the_recorder_adds_up_blocks_also_failed_ones():
    now = iter([1.0, 3.0, 10.0, 10.5, 20.0, 21.0])
    request = HeldSlots(0.0)
    with request.holding("db", clock=lambda: next(now)):
        pass
    with pytest.raises(KeyError), request.holding("db", clock=lambda: next(now)):
        raise KeyError("x")
    with request.holding("model", clock=lambda: next(now)):
        pass
    assert request.held == {"db": 2.5, "model": 1.0}


def test_two_requests_do_not_share_their_records():
    one, two = HeldSlots(0.0), HeldSlots(0.0)
    with one.holding("db"):
        pass
    assert two.held == {}


@pytest.mark.parametrize(
    ("held", "slots", "options", "reason"),
    [
        ({"db": 1.0}, {}, {}, "slots of 'db'"),
        ({"db": -1.0}, {"db": 1}, {}, "cannot be held"),
        ({"db": math.nan}, {"db": 1}, {}, "cannot be held"),
        ({"db": 1.0}, {"db": 0}, {}, "at least one slot"),
        ({}, {}, {"warmup": -1}, "warmup"),
        ({}, {}, {"min_requests": 0}, "min_requests"),
    ],
)
def test_impossible_figures_are_refused(held, slots, options, reason):
    with pytest.raises(ValueError, match=reason):
        capacity_from_slots([HeldSlots(0.0, held)], slots, **options)


def test_the_benchmark_predicts_what_latency_cannot():
    services = SUITE.datasets["small"]()
    latency, slots = (variant.run(services) for variant in SUITE.variants)
    assert SUITE.equivalent(latency, slots)
    assert max(slots.errors) < 0.1 < min(latency.errors)
