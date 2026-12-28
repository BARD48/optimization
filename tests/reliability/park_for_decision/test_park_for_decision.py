import asyncio
import sqlite3
import threading

import pytest

from velopt.reliability.park_for_decision import (
    Action,
    DecisionStore,
    NotEntitled,
    NotWaiting,
    ParkedExpired,
    StepChanged,
    StepFailed,
)
from velopt.reliability.park_for_decision.baseline import WaitInRequest


class Clock:
    now = 1000.0

    def __call__(self):
        return self.now


def make(tmp_path, perform=lambda x: x * 2, definition="v1", clock=None, **options):
    actions = {"a": Action(perform, definition)}
    return DecisionStore(tmp_path / "d.db", actions, clock=clock or Clock(), **options)


def yes(store, view, by="ana", approve=True):
    return store.decide(view.id, by=by, approve=approve, digest=view.digest)


def test_runs_once_after_a_restart(tmp_path):
    ran = []
    clock = Clock()
    with make(tmp_path, lambda x: ran.append(x) or "ok", clock=clock) as store:
        view = store.park("a", {"n": 1}, deciders=["ana"], ttl=10)
    with make(tmp_path, lambda x: ran.append(x) or "ok", clock=clock) as store:
        assert store.show(view.id, by="ana").inputs == {"n": 1}
        assert yes(store, view).state == "done"
        with pytest.raises(NotWaiting) as again:
            yes(store, view)
        assert again.value.state == "done"
    assert ran == [{"n": 1}]


def test_only_the_entitled_party_sees_and_decides(tmp_path):
    with make(tmp_path) as store:
        view = store.park("a", 1, deciders={"ana"}, ttl=10)
        with pytest.raises(NotEntitled):
            store.show(view.id, by="bob")
        with pytest.raises(NotEntitled):
            yes(store, view, by="bob")
        assert store.status(view.id).state == "waiting"


def test_rejection_runs_nothing(tmp_path):
    ran = []
    with make(tmp_path, ran.append) as store:
        view = store.park("a", 1, deciders={"ana"}, ttl=10)
        assert yes(store, view, approve=False).state == "rejected"
    assert ran == []


def test_an_expired_record_never_runs(tmp_path):
    ran, clock = [], Clock()
    with make(tmp_path, ran.append, clock=clock) as store:
        view = store.park("a", 1, deciders={"ana"}, ttl=10)
        other = store.park("a", 2, deciders={"ana"}, ttl=10)
        clock.now += 10
        assert store.status(view.id).state == "expired"
        with pytest.raises(ParkedExpired):
            store.show(view.id, by="ana")
        with pytest.raises(ParkedExpired):
            yes(store, view)
        assert store.sweep() == 1
        with pytest.raises(ParkedExpired):
            yes(store, other)
    assert ran == []


def test_a_changed_definition_or_input_is_refused(tmp_path):
    ran, clock = [], Clock()
    with make(tmp_path, ran.append, clock=clock) as store:
        view = store.park("a", 1, deciders={"ana"}, ttl=10)
    with make(tmp_path, ran.append, definition="v2", clock=clock) as store:
        with pytest.raises(StepChanged):
            yes(store, view)
        with pytest.raises(StepChanged):
            store.show(view.id, by="ana")
    db = sqlite3.connect(tmp_path / "d.db")
    db.execute("UPDATE parked SET inputs = '999'")
    db.commit()
    db.close()
    with make(tmp_path, ran.append, clock=clock) as store:
        with pytest.raises(StepChanged):
            yes(store, view)
        with pytest.raises(StepChanged):
            store.decide(view.id, by="ana", approve=True, digest="0" * 64)
    assert ran == []


def test_two_decisions_at_once_run_the_step_once(tmp_path):
    ran, outcomes = [], []
    gate = threading.Barrier(4)
    with make(tmp_path, lambda x: ran.append(x)) as store:
        view = store.park("a", 1, deciders={"ana"}, ttl=10)

        def answer():
            gate.wait(5)
            try:
                outcomes.append(yes(store, view).state)
            except NotWaiting:
                outcomes.append("late")

        threads = [threading.Thread(target=answer) for _ in range(4)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(5)
    assert ran == [1] and sorted(outcomes) == ["done", "late", "late", "late"]


@pytest.mark.parametrize(
    ("error", "state"), [(StepFailed("no"), "failed"), (ConnectionError("?"), "unknown")]
)
def test_a_step_that_raises_is_failed_or_unknown(tmp_path, error, state):
    def perform(_):
        raise error

    with make(tmp_path, perform) as store:
        view = store.park("a", 1, deciders={"ana"}, ttl=10)
        assert yes(store, view).state == state
        with pytest.raises(NotWaiting):
            yes(store, view)


def test_an_interrupted_step_is_not_left_running(tmp_path):
    def perform(_):
        raise KeyboardInterrupt

    with make(tmp_path, perform) as store:
        view = store.park("a", 1, deciders={"ana"}, ttl=10)
        with pytest.raises(KeyboardInterrupt):
            yes(store, view)
        assert store.status(view.id).state == "unknown"


def test_a_step_without_an_end_becomes_unknown_and_a_late_end_counts(tmp_path):
    clock, seen = Clock(), []
    with make(tmp_path, lambda x: None, clock=clock, run_limit=5) as store:

        def perform(_):
            clock.now += 6
            seen.append(store.status(view.id).state)
            return "late"

        store._actions["a"] = Action(perform, "v1")
        view = store.park("a", 1, deciders={"ana"}, ttl=100)
        record = yes(store, view)
    assert seen == ["unknown"] and (record.state, record.result) == ("done", "late")


def test_bad_arguments(tmp_path):
    def check(value):
        if value < 0:
            raise ValueError("negative")

    with DecisionStore(tmp_path / "x.db", {"a": Action(abs, "1", check)}) as store:
        for inputs, deciders, ttl in [(-1, {"a"}, 1), (1, set(), 1), (1, "ana", 1), (1, {"a"}, 0)]:
            with pytest.raises(ValueError):
                store.park("a", inputs, deciders=deciders, ttl=ttl)
        with pytest.raises(KeyError):
            store.park("nothing", 1, deciders={"a"}, ttl=1)
        with pytest.raises(KeyError):
            store.status("missing")
    with pytest.raises(ValueError):
        DecisionStore(tmp_path / "x.db", {}, run_limit=0)


def test_the_baseline_gives_the_same_result(tmp_path):
    async def main():
        held = []
        desk = WaitInRequest(
            {"a": Action(lambda x: x * 2, "1")}, places=1, hold=lambda: 1, release=held.append
        )
        asked = []
        task = asyncio.create_task(desk.run("a", 4, deciders={"ana"}, ttl=5, ask=asked.append))
        while not asked:
            await asyncio.sleep(0)
        with pytest.raises(NotEntitled):
            desk.decide(asked[0], by="bob", approve=True)
        desk.decide(asked[0], by="ana", approve=True)
        return await asyncio.wait_for(task, 5), held

    result, released = asyncio.run(main())
    with make(tmp_path) as store:
        assert yes(store, store.park("a", 4, deciders={"ana"}, ttl=5)).result == result == 8
    assert released == [1]
