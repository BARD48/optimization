import random
import sqlite3
import threading
from datetime import UTC, datetime, time, timedelta, timezone

import pytest

from velopt.reliability.budget_shares import SharedBudget, ShareSpent


class Clock:
    def __init__(self, hour=12, day=6):
        self.now = datetime(2030, 5, day, hour, tzinfo=UTC)

    def __call__(self):
        return self.now


@pytest.fixture
def make(tmp_path):
    made = []

    def budget(path=":memory:", **options):
        options = {"total": 100, "shares": {"users": 60, "bulk": 30}, "clock": Clock(), **options}
        made.append(SharedBudget(path if path == ":memory:" else tmp_path / path, **options))
        return made[-1]

    yield budget
    for each in made:
        each.close()


def spend_all(budget, kind, *, final=False):
    granted = 0
    while True:
        try:
            budget.spend(kind, final=final)
        except ShareSpent as error:
            assert error.kind == kind and error.left == 0
            return granted
        granted += 1


def test_no_kind_gets_at_the_share_of_another_or_at_the_reserve(make):
    budget = make()
    assert spend_all(budget, "bulk") == 30
    assert budget.left("users") == 60 and spend_all(budget, "users") == 60
    assert budget.left("bulk") == 0 and budget.left("bulk", final=True) == 10
    assert spend_all(budget, "users", final=True) == 10
    assert spend_all(budget, "bulk", final=True) == 0
    assert budget.spent_today() == {"users": 70, "bulk": 30}


def test_a_final_step_uses_its_own_share_first(make):
    budget = make()
    budget.spend("users", 58)
    charge = budget.spend("users", 5, final=True)
    assert (charge.from_share, charge.from_reserve, charge.amount) == (2, 3, 5)
    assert budget.left("bulk") == 30 and budget.left("bulk", final=True) == 37


def test_a_charge_is_granted_whole_or_not_at_all(make):
    budget = make()
    with pytest.raises(ShareSpent) as caught:
        budget.spend("bulk", 31)
    assert (caught.value.amount, caught.value.left) == (31, 30)
    assert budget.spent_today() == {"users": 0, "bulk": 0}
    budget.spend("bulk", 30)


def test_a_new_day_begins_at_midnight_in_the_zone(make):
    clock = Clock(hour=3)
    zone = timezone(timedelta(hours=-5))
    budget = make(zone=zone, clock=clock)  # 22:00 on the 5th there
    spend_all(budget, "bulk")
    with pytest.raises(ShareSpent) as caught:
        budget.spend("bulk")
    assert caught.value.resets_at == datetime(2030, 5, 6, 5, tzinfo=UTC)
    clock.now = datetime(2030, 5, 6, 4, 59, tzinfo=UTC)
    assert budget.left("bulk") == 0
    clock.now = caught.value.resets_at
    assert budget.left("bulk") == 30 and budget.spent_today() == {"users": 0, "bulk": 0}


def test_unused_shares_are_released_late_but_the_reserve_is_not(make):
    clock = Clock(hour=19)
    budget = make(release_at=time(20), clock=clock)
    budget.spend("users", 10)
    assert spend_all(budget, "bulk") == 30
    clock.now = clock.now.replace(hour=20)
    assert budget.left("bulk") == 50 == budget.left("users")
    assert spend_all(budget, "bulk") == 50
    assert budget.left("users") == 0 and spend_all(budget, "users", final=True) == 10
    clock.now += timedelta(hours=4)
    assert budget.left("bulk") == 30 and budget.left("users") == 60


def test_a_refund_goes_back_once_and_to_its_own_day(make):
    clock = Clock()
    budget = make(clock=clock)
    charge = budget.spend("bulk", 30)
    assert charge.refund() is True and charge.refund() is False
    assert budget.left("bulk") == 30
    yesterday = budget.spend("bulk", 20)
    final = budget.spend("bulk", 15, final=True)
    clock.now += timedelta(days=1)
    budget.spend("bulk", 7)
    yesterday.refund()
    assert budget.left("bulk") == 23
    clock.now -= timedelta(days=1)
    assert budget.left("bulk") == 20 and budget.left("bulk", final=True) == 25
    final.refund()
    assert budget.left("bulk", final=True) == 40


def test_the_block_refunds_on_every_kind_of_failure(make):
    budget = make()
    with budget.charged("users", 5) as charge:
        assert budget.left("users") == 55
    assert not charge.refunded and budget.left("users") == 55
    for error in (OSError, KeyboardInterrupt):
        with pytest.raises(error), budget.charged("users", 5):
            raise error
    assert budget.left("users") == 55
    with pytest.raises(ShareSpent), budget.charged("bulk", 31):
        raise AssertionError("the block must not run")


def test_it_survives_a_restart_and_is_shared_between_processes(make):
    first, second = make("budget.sqlite"), make("budget.sqlite")
    first.spend("users", 40)
    assert second.left("users") == 20
    second.spend("users", 20)
    first.close()
    assert make("budget.sqlite").left("users") == 0
    assert make("budget.sqlite", name="another").left("users") == 60


def test_many_threads_never_get_more_than_there_is(make):
    budgets = [make("budget.sqlite", total=80, shares={"users": 36, "bulk": 24}) for _ in range(3)]
    granted, lock, start = {"users": 0, "bulk": 0}, threading.Lock(), threading.Barrier(6)

    def work(seed):
        pick, budget = random.Random(seed), budgets[seed % 3]
        start.wait(10)
        for _ in range(15):
            kind, amount = pick.choice(["users", "bulk"]), pick.randint(1, 4)
            try:
                charge = budget.spend(kind, amount, final=kind == "users")
            except ShareSpent:
                continue
            if pick.random() < 0.2:
                assert charge.refund()
            else:
                with lock:
                    granted[kind] += amount

    threads = [threading.Thread(target=work, args=(seed,)) for seed in range(6)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(60)
        assert not thread.is_alive()
    assert budgets[0].spent_today() == granted
    assert granted["bulk"] <= 24 and granted["users"] <= 36 + 20


def test_a_smaller_budget_during_the_day(make):
    make("budget.sqlite").spend("users", 50)
    smaller = make("budget.sqlite", total=40, shares={"users": 30, "bulk": 5})
    assert smaller.left("users") == 0 and smaller.left("bulk") == 0
    assert smaller.left("bulk", final=True) == 5


def test_old_days_are_dropped(make, tmp_path):
    clock = Clock()
    budget = make("budget.sqlite", clock=clock)
    for _ in range(36):
        budget.spend("users")
        clock.now += timedelta(days=1)
    with sqlite3.connect(tmp_path / "budget.sqlite") as db:
        (days,) = db.execute("SELECT count(*) FROM budget_spent").fetchone()
    db.close()
    assert days == 32


def test_wrong_arguments(make):
    for wrong in (
        {"total": 0},
        {"total": 80},
        {"shares": {"users": -1}},
    ):
        with pytest.raises(ValueError, match="total"):
            make(**wrong)
    budget = make()
    with pytest.raises(ValueError, match="amount"):
        budget.spend("users", 0)
    with pytest.raises(ValueError, match="the kinds are users, bulk"):
        budget.spend("guests")
    with pytest.raises(ValueError, match="zone"):
        make(clock=lambda: datetime(2030, 1, 1)).left("users")
    assert budget.left("users") == 60
