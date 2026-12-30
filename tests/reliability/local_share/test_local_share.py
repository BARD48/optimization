import sqlite3
import threading

import pytest

from velopt.reliability.local_share import SharedLimiter, SqliteLeases, StoreUnavailable
from velopt.reliability.local_share.baseline import StoreOnlyLimiter
from velopt.reliability.local_share.benchmark import Breakable


class Clock:
    now = 0.0

    def __call__(self):
        return self.now


class World:
    """A store with a clock of its own that the test can set, and a way to count its rows."""

    def __init__(self, path):
        self.path = path
        self.side = sqlite3.connect(path, isolation_level=None)
        self.side.execute("CREATE TABLE clock (now REAL)")
        self.side.execute("INSERT INTO clock VALUES (1000)")
        self.leases = SqliteLeases(path, now="(SELECT now FROM clock)")
        self.store = Breakable(self.leases)

    def pass_time(self, seconds):
        self.side.execute("UPDATE clock SET now = now + ?", (seconds,))

    def rows(self):
        return self.side.execute(
            "SELECT count(*) FROM leases WHERE expires > (SELECT now FROM clock)"
        ).fetchone()[0]

    def limiters(self, count, limit, clock=None, **options):
        return [
            SharedLimiter(
                self.store,
                "work",
                limit=limit,
                instance=number,
                instances=count,
                lease_seconds=30,
                clock=clock or Clock(),
                **options,
            )
            for number in range(count)
        ]


@pytest.fixture
def world(tmp_path):
    world = World(tmp_path / "leases.db")
    yield world
    world.leases.close()
    world.side.close()


def grab(limiter, most=100):
    held = []
    while len(held) < most and (lease := limiter.acquire()):
        held.append(lease)
    return held


def test_the_total_is_never_above_the_limit_with_many_threads(tmp_path):
    stores = [SqliteLeases(tmp_path / "leases.db", timeout=30) for _ in range(3)]
    limiters = [
        SharedLimiter(store, "work", limit=4, instance=n, instances=3)
        for n, store in enumerate(stores)
    ]
    gauge, active, most, granted = threading.Lock(), 0, 0, 0
    barrier, errors = threading.Barrier(9), []

    def work(limiter):
        nonlocal active, most, granted
        try:
            barrier.wait(10)
            for _ in range(12):
                lease = limiter.acquire()
                if lease is None:
                    continue
                assert not lease.local
                with gauge:
                    active += 1
                    granted += 1
                    most = max(most, active)
                with gauge:
                    active -= 1
                limiter.release(lease)
        except Exception as error:
            errors.append(error)

    threads = [threading.Thread(target=work, args=(limiters[n % 3],)) for n in range(9)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(60)
        assert not thread.is_alive()
    for store in stores:
        store.close()
    assert errors == [] and 1 <= most <= 4 and granted > 0


def test_one_instance_may_use_the_whole_limit_and_gives_it_back(world):
    first, second = world.limiters(2, 5)
    held = grab(first)
    assert len(held) == 5 and second.acquire() is None and world.rows() == 5
    first.release(held.pop())
    first.release(held[0])
    first.release(held.pop(0))  # twice: no harm
    assert len(grab(second)) == 2


def test_a_dead_instance_frees_its_leases_by_the_clock_of_the_store(world):
    wrong = Clock()
    wrong.now = 9e9  # the clock of an instance says nothing
    dead, other = world.limiters(1, 3)[0], world.limiters(1, 3, clock=wrong)[0]
    assert len(grab(dead)) == 3
    world.pass_time(29)
    assert other.acquire() is None
    world.pass_time(1)
    assert len(grab(other)) == 3


def test_renewing_keeps_a_lease_and_tells_when_it_is_lost(world):
    clock = Clock()
    limiter, other = world.limiters(2, 1, clock=clock)
    lease = limiter.acquire()
    for _ in range(4):
        clock.now += 20
        world.pass_time(20)
        assert limiter.renew(lease)
    world.pass_time(30)  # for the store it has ended, whatever this instance thinks
    taken = other.acquire()
    assert taken and not limiter.renew(lease) and not limiter.renew(lease)
    assert other.renew(taken) and world.rows() == 1


@pytest.mark.parametrize(("limit", "count"), [(10, 4), (3, 5), (8, 3), (1, 1)])
def test_without_the_store_the_parts_add_up_to_the_limit(world, limit, count):
    limiters = world.limiters(count, limit)
    world.store.down = True
    held = [grab(limiter) for limiter in limiters]
    assert [len(leases) for leases in held] == [limiter.share for limiter in limiters]
    assert sum(map(len, held)) == limit
    assert all(lease.local for leases in held for lease in leases)
    assert all(limiter.degraded for limiter in limiters if limiter.share)


def test_leases_from_before_the_outage_count_against_the_part(world):
    first, second = world.limiters(2, 6)
    held = grab(first, 4)
    world.store.down = True
    assert grab(first) == []  # holds 4, its part is 3
    first.release(held.pop())
    first.release(held.pop())
    assert len(grab(first)) == 1 and len(grab(second)) == 3


def test_when_the_store_is_back_it_learns_first_what_is_in_use(world):
    clock = Clock()
    first, second = world.limiters(2, 4, clock=clock, retry_after=5)
    old = grab(first, 1)
    world.store.down = True
    new = grab(first) + grab(second)
    assert len(new) == 3
    world.pass_time(29)
    clock.now += 29
    for lease in old + new[:1]:
        assert first.renew(lease)
    for lease in new[1:]:
        assert second.renew(lease)
    world.pass_time(20)  # the store has forgotten the old one by now
    clock.now += 20
    world.store.down = False
    assert world.rows() == 0
    assert first.acquire() is not None  # the second one is not back yet, its leases are unknown
    assert world.rows() == 3 and not first.degraded
    assert second.acquire() is None  # now it is, and the total is above the limit
    assert world.rows() == 5
    for lease in old + new[:1]:
        first.release(lease)
    assert world.rows() == 3 and len(grab(second)) == 1


def test_the_store_is_left_alone_for_a_while_after_a_failure(world):
    clock, calls = Clock(), []
    limiter = world.limiters(1, 5, clock=clock, retry_after=5)[0]
    take = world.store.take
    world.store.take = lambda *arguments: calls.append(1) or take(*arguments)
    world.store.down = True
    for _ in range(4):
        limiter.acquire()
    assert len(calls) == 1
    clock.now += 5
    world.store.down = False
    assert limiter.acquire().local is False and len(calls) == 2 and world.rows() == 5


def test_a_holder_that_does_not_renew_during_an_outage_is_forgotten(world):
    clock = Clock()
    limiter = world.limiters(1, 2, clock=clock)[0]
    world.store.down = True
    lost = grab(limiter)
    clock.now += 30
    assert not limiter.renew(lost[0]) and len(grab(limiter)) == 2


def test_an_outage_during_release_and_renew(world):
    limiter = world.limiters(1, 2, retry_after=0)[0]
    first, second = grab(limiter)
    world.store.down = True
    assert limiter.renew(first)
    limiter.release(second)
    world.store.down = False
    assert limiter.renew(first) and world.rows() == 2  # the released one ends by itself
    world.pass_time(29)
    assert limiter.renew(first)
    world.pass_time(1)
    assert world.rows() == 1


def test_a_store_that_is_locked_or_missing_is_unavailable(world, tmp_path):
    impatient = SqliteLeases(world.path, timeout=0, now="(SELECT now FROM clock)")
    limiter = SharedLimiter(impatient, "work", limit=2, instance=0, instances=1, retry_after=0)
    assert not limiter.acquire().local
    world.side.execute("BEGIN IMMEDIATE")
    with pytest.raises(StoreUnavailable, match="locked"):
        impatient.take("work", "x", 9, 1)
    assert limiter.acquire().local
    world.side.execute("COMMIT")
    assert limiter.acquire() is None and world.rows() == 2
    impatient.close()
    with pytest.raises(StoreUnavailable):
        SqliteLeases(tmp_path / "missing" / "leases.db").drop("work", "x")


def test_names_are_separate(world):
    assert world.store.take("a", "1", 1, 30) and world.store.take("b", "1", 1, 30)
    assert not world.store.take("a", "2", 1, 30)


def test_the_real_clock_of_sqlite_counts_seconds(tmp_path):
    store = SqliteLeases(tmp_path / "leases.db")
    assert store.take("a", "1", 1, 3600) and not store.take("a", "2", 1, 3600)
    assert store.renew("a", "1", -1) and store.take("a", "2", 1, 3600)
    store.close()


def test_the_usual_way_stops_everybody_or_nobody(world):
    wait = StoreOnlyLimiter(world.store, "work", limit=3)
    free = StoreOnlyLimiter(world.store, "work", limit=3, open_when_down=True)
    lease = wait.acquire()
    world.store.down = True
    assert grab(wait) == [] and len(grab(free, 50)) == 50
    world.store.down = False
    wait.release(lease)
    assert world.rows() == 0


@pytest.mark.parametrize(
    "options",
    [
        {"limit": 0},
        {"instance": 2},
        {"instance": -1},
        {"instances": 0},
        {"lease_seconds": 0},
        {"retry_after": -1},
    ],
)
def test_impossible_settings_are_refused(world, options):
    with pytest.raises(ValueError):
        SharedLimiter(world.store, "x", **{"limit": 1, "instance": 0, "instances": 2, **options})
