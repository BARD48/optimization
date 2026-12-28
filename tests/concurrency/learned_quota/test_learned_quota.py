import random
import sys
import threading

import pytest

from velopt.concurrency.learned_quota import LearnedQuota, baseline


class Service:
    """Counts by minutes of its own clock, which may differ from ours."""

    def __init__(self, quota, ahead=0.0):
        self.quota, self.ahead = quota, ahead
        self.minute, self.accepted, self.refusals = None, 0, 0

    def accepts(self, now):
        minute = (now + self.ahead) // 60
        if minute != self.minute:
            self.minute, self.accepted = minute, 0
        if self.accepted >= self.quota:
            self.refusals += 1
            return False
        self.accepted += 1
        return True


class World:
    def __init__(self, **options):
        self.now = 0.0
        self.learned = LearnedQuota(clock=lambda: self.now, **options)

    def use(self, service, calls=10**6, *, target=None, background=False):
        """Send until the gate or the number of calls says stop. Returns the accepted calls."""
        accepted = 0
        for _ in range(calls):
            if self.learned.ask(target, background=background):
                break
            if service.accepts(self.now):
                accepted += 1
            else:
                self.learned.refused(target)
        return accepted

    def minutes(self, service, count, **use):
        accepted = []
        for _ in range(count):
            self.now = (self.now // 60 + 1) * 60 + 10
            accepted.append(self.use(service, **use))
        return accepted


@pytest.mark.parametrize("quota", [1, 2, 7, 60, 333, 900])
def test_the_quota_is_found_and_then_kept(quota):
    world, service = World(start=10), Service(quota)
    world.minutes(service, 20)
    assert quota * 0.95 - 1 <= world.learned.estimate() <= quota * 1.05 + 1
    service.refusals = 0
    accepted = world.minutes(service, 100)
    assert min(accepted) >= quota * 0.94 - 1  # nearly all of it is used
    assert service.refusals <= 100 // 3  # trying more is rare


def test_the_usual_way_never_learns():
    now = 0.0
    guessed, service = baseline.GuessedQuota(30, clock=lambda: now), Service(11)
    for minute in range(50):
        now = minute * 60 + 10.0
        while guessed.ask() == 0:
            if not service.accepts(now):
                guessed.refused()
    assert service.refusals == 50


def test_it_follows_a_quota_that_changes():
    world, service = World(start=50), Service(50)
    world.minutes(service, 10)
    service.quota = 10
    world.minutes(service, 5)
    assert 10 <= world.learned.estimate() <= 11
    service.quota = 20
    world.minutes(service, 40)
    assert 19 <= world.learned.estimate() <= 21


def test_calls_side_by_side_are_all_corrected():
    world = World(start=100)
    world.now = 30.0
    assert all(world.learned.ask() == 0 for _ in range(100))
    for _ in range(40):  # sixty were accepted, and the refusals come one by one
        world.learned.refused()
    assert world.learned.estimate() == 60
    assert world.learned.ask() == 30


@pytest.mark.parametrize(("second", "wait"), [(0, 3), (2.9, 3), (57.1, 2.9), (59, 1)])
def test_a_refusal_near_the_edge_teaches_nothing(second, wait):
    world = World(start=40, edge=0.05)
    world.now = 600.0 + second
    for _ in range(5):
        assert world.learned.ask() == 0
    world.learned.refused()
    assert world.learned.estimate() == 40
    assert world.learned.ask() == pytest.approx(wait)
    world.now += wait + 0.01
    assert world.learned.ask() == 0


def test_a_clock_that_differs_a_little_does_not_spoil_the_estimate():
    for ahead in (-2.0, 2.0):
        world, service = World(start=30, patience=10**6), Service(30, ahead)
        for minute in range(1, 200):
            for second in (0, 1, 2, 4, 20, 57.5, 59):
                world.now = minute * 60 + second
                world.use(service, 20)
        assert world.learned.estimate() == 30


def test_one_window_lowers_it_to_half_at_most():
    world = World(start=64)
    seen = []
    for minute in range(8):
        world.now = minute * 60 + 30
        assert world.learned.ask() == 0
        world.learned.refused()  # refused although nothing was sent before: somebody else did
        world.learned.refused()
        seen.append(world.learned.estimate())
    assert seen == [32, 16, 8, 4, 2, 1, 1, 1]


def test_it_never_leaves_its_range():
    world, pick = World(start=20, lowest=5, highest=90, patience=1), random.Random(2)
    seen = set()
    for minute in range(1200):
        world.now = minute * 60 + pick.uniform(0, 59)
        strict = minute // 200 % 2
        world.use(Service(pick.choice((0, 3, 50)) if strict else 10**9))
        seen.add(world.learned.estimate())
    assert min(seen) == 5 and max(seen) == 90


def test_it_grows_only_if_somebody_had_to_wait():
    world, service = World(start=10), Service(10**9)
    world.minutes(service, 50, calls=10)
    assert world.learned.estimate() == 10
    world.minutes(service, 2)
    world.minutes(service, 1, calls=1)
    assert world.learned.estimate() == 40


def test_after_a_refusal_it_tries_more_only_now_and_then():
    world, service = World(start=40, patience=4), Service(20)
    world.minutes(service, 1)
    estimates = []
    for _ in range(12):
        world.minutes(service, 1)
        estimates.append(world.learned.estimate())
    # four full windows, one try that is refused, and again
    assert estimates == [20, 20, 20, 20, 20, 20, 20, 20, 20, 20, 20, 20]
    assert service.refusals == 1 + 2


def test_background_callers_leave_the_reserve():
    world, service = World(start=50, reserve=0.2), Service(10**9)
    world.now = 10.0
    assert world.use(service, background=True) == 40
    assert world.learned.ask(background=True) == 50
    assert world.use(service) == 10
    world.now = 70.0  # doubled, and this time the foreground is first
    assert world.use(service, 85) == 85
    assert world.learned.ask(background=True) > 0 == world.learned.ask()


def test_background_callers_do_not_eat_into_the_reserve_by_trying():
    world, service = World(start=100), Service(100)
    world.minutes(service, 2)  # doubled and refused: now it is known
    world.minutes(service, 2)
    before = world.learned.estimate()
    assert world.minutes(service, 100, background=True)[-1] == before - int(before * 0.2)
    assert world.learned.estimate() == before


def test_a_tiny_quota_does_not_starve_background_callers():
    world = World(start=1)
    assert world.learned.ask(background=True) == 0


def test_targets_are_separate_and_their_number_is_bounded():
    world = World(start=8, max_targets=3)
    world.now = 30.0
    assert world.use(Service(4), target="a") == 4
    assert [world.learned.estimate(name) for name in "ab"] == [4, 8]
    for number in range(100):
        world.learned.ask(number)
        assert world.learned.estimate("a") == 4  # in use, so it stays
    assert len(world.learned._targets) == 3


def test_the_hint_of_the_service_counts():
    world = World(start=10)
    world.now = 30.0
    world.learned.ask()
    world.learned.refused(retry_after=100)
    assert world.learned.ask() == 100
    world.now = 129.0
    assert world.learned.ask() == 1
    world.now = 130.0
    assert world.learned.ask() == 0


def test_a_clock_that_is_set_back_does_not_close_the_gate():
    world = World(start=10)
    world.now = 7200.0 + 30
    world.learned.ask()
    world.learned.refused()
    world.now = 30.0
    assert world.learned.ask() == 0


def test_many_threads_get_exactly_the_estimate():
    learned = LearnedQuota(start=500, clock=lambda: 90.0)
    start, counts = threading.Barrier(8), []

    def work():
        start.wait(10)
        counts.append(sum(learned.ask() == 0 for _ in range(300)))

    before = sys.getswitchinterval()
    sys.setswitchinterval(1e-5)
    try:
        threads = [threading.Thread(target=work) for _ in range(8)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(20)
    finally:
        sys.setswitchinterval(before)
    assert len(counts) == 8 and sum(counts) == 500


@pytest.mark.parametrize(
    "arguments",
    [
        {"start": 0},
        {"start": 5, "lowest": 6},
        {"start": 5, "highest": 4},
        {"window": 0},
        {"reserve": 1},
        {"edge": 0.5},
        {"patience": 0},
        {"max_targets": 0},
    ],
)
def test_wrong_arguments(arguments):
    with pytest.raises(ValueError, match="must"):
        LearnedQuota(**arguments)
