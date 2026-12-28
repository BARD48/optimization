import threading
from collections import namedtuple
from dataclasses import dataclass

import pytest

from velopt.reliability.settings_snapshot import LiveSettings, freeze
from velopt.reliability.settings_snapshot.baseline import StoreSettings


def test_a_change_becomes_current_as_a_whole_and_old_holders_keep_theirs():
    store = {"a": 1, "b": 1}
    live = LiveSettings(lambda: dict(store))
    before = live.current
    store.update(a=2, b=2)
    assert live.current is before
    assert live.refresh() is True
    assert (before.version, dict(before.value)) == (1, {"a": 1, "b": 1})
    assert (live.current.version, dict(live.current.value)) == (2, {"a": 2, "b": 2})
    assert live.refresh() is False and live.current.version == 2


def test_reading_the_store_directly_can_mix_two_versions():
    store = {"a": 1, "b": 1}
    direct = StoreSettings(lambda: dict(store))
    first = direct.get("a")
    store.update(a=2, b=2)
    assert (first, direct.get("b")) == (1, 2)


@pytest.mark.parametrize("problem", ["invalid", "unreachable"])
def test_a_bad_version_keeps_the_old_one_and_is_reported(problem):
    state, rejected = {"limit": 5}, []

    def load():
        if state["limit"] is None:
            raise ConnectionError("store")
        return dict(state)

    def validate(raw):
        if raw["limit"] < 1:
            raise ValueError("limit")
        return raw

    live = LiveSettings(load, validate=validate, on_reject=rejected.append)
    good = live.current
    state["limit"] = 0 if problem == "invalid" else None
    assert live.refresh() is False and live.refresh() is False
    assert live.current is good and len(rejected) == 2
    kind = ValueError if problem == "invalid" else ConnectionError
    assert type(live.last_error) is kind
    state["limit"] = 6
    assert live.refresh() is True and live.last_error is None and live.current.version == 2


def test_the_first_version_must_be_good():
    with pytest.raises(KeyError):
        LiveSettings(dict, validate=lambda raw: raw["missing"])
    with pytest.raises(ValueError):
        LiveSettings(dict, poll=0)


def test_the_default_report_does_not_quote_the_error(caplog):
    state = {"key": "secret-1"}
    live = LiveSettings(lambda: dict(state), validate=lambda raw: {"n": raw["key"].index("1")})
    state["key"] = "secret"
    live.refresh()
    assert "ValueError" in caplog.text and "secret" not in caplog.text


def test_values_are_frozen_through_and_through():
    raw = {"list": [1, {"x": [2]}], "set": {1}, "tuple": (1, [2])}
    live = LiveSettings(lambda: raw)
    value = live.current.value
    raw["list"][1]["x"].append(3)
    raw["set"].add(9)
    assert value["list"][1]["x"] == (2,) and value["set"] == frozenset({1})
    assert value["tuple"] == (1, (2,))
    with pytest.raises(TypeError):
        value["list"] = 1
    with pytest.raises(TypeError):
        value["list"][1]["x"] = 1
    with pytest.raises(AttributeError):
        live.current.version = 7
    point = namedtuple("point", "x y")(1, 2)
    assert freeze(point) is point


def test_a_validated_object_is_kept_as_it_is():
    @dataclass(frozen=True)
    class Settings:
        port: int

    live = LiveSettings(lambda: {"port": "80"}, validate=lambda raw: Settings(int(raw["port"])))
    assert live.current.value == Settings(80) and live.refresh() is False


def test_readers_never_see_a_mixture_and_versions_only_rise():
    number, ended = 0, threading.Event()
    live = LiveSettings(lambda: {"a": number, "b": [number], "c": {"d": number}})
    wrong, barrier = [], threading.Barrier(5)

    def read():
        barrier.wait(10)
        last = 0
        while not ended.is_set():
            now = live.current
            value = now.value
            if not value["a"] == value["b"][0] == value["c"]["d"] or now.version < last:
                wrong.append(now)
            last = now.version

    readers = [threading.Thread(target=read) for _ in range(4)]
    for reader in readers:
        reader.start()
    barrier.wait(10)
    for number in range(1, 2000):  # noqa: B007 - read by ``load``
        live.refresh()
    ended.set()
    for reader in readers:
        reader.join(10)
        assert not reader.is_alive()
    assert wrong == [] and live.current.version == 2000


def test_an_older_reading_never_replaces_a_newer_one():
    entered, go_on = threading.Event(), threading.Event()
    store, slow = {"n": 1}, [False]

    def load():
        copy = dict(store)
        if slow.pop() if slow else False:
            entered.set()
            go_on.wait(10)
        return copy

    live = LiveSettings(load)
    store["n"] = 2
    slow.append(True)
    first = threading.Thread(target=live.refresh)
    first.start()
    assert entered.wait(10)
    store["n"] = 3
    second = threading.Thread(target=live.refresh)
    second.start()
    go_on.set()
    first.join(10)
    second.join(10)
    assert not first.is_alive() and not second.is_alive()
    assert live.current.value["n"] == 3


def test_an_announcement_during_a_refresh_is_not_lost():
    store, loads = {"n": 0}, threading.Semaphore(0)
    in_load, go_on = threading.Event(), threading.Event()
    blocking = [False]

    def load():
        copy = dict(store)
        if blocking[0]:
            in_load.set()
            go_on.wait(10)
        loads.release()
        return copy

    live = LiveSettings(load, poll=3600)
    assert loads.acquire(timeout=10)
    with live:
        blocking[0] = True
        store["n"] = 1
        live.notify()
        assert in_load.wait(10)
        blocking[0] = False
        store["n"] = 2  # after the store was read, before the refresh ended
        live.notify()
        go_on.set()
        assert loads.acquire(timeout=10) and loads.acquire(timeout=10)
    assert live.current.value["n"] == 2


def test_without_any_announcement_the_poll_finds_the_change():
    changed = threading.Event()
    store = {"n": 0}

    def validate(raw):
        if raw["n"]:
            changed.set()
        return raw

    with LiveSettings(lambda: dict(store), validate=validate, poll=0.01) as live:
        store["n"] = 1
        assert changed.wait(10)
    assert live.current.value["n"] == 1


def test_a_failing_on_reject_does_not_end_the_watch():
    store, called, changed = {"n": 1}, threading.Event(), threading.Event()

    def validate(raw):
        if raw["n"] == 0:
            raise ValueError
        if raw["n"] == 2:
            changed.set()
        return raw

    def on_reject(error):
        called.set()
        raise RuntimeError("no pager")

    with LiveSettings(
        lambda: dict(store), validate=validate, poll=3600, on_reject=on_reject
    ) as live:
        store["n"] = 0
        live.notify()
        assert called.wait(10)
        store["n"] = 2
        live.notify()
        assert changed.wait(10)
    assert live.current.value["n"] == 2


def test_the_thread_ends_and_can_be_started_again():
    before = set(threading.enumerate())
    live = LiveSettings(lambda: {"n": 1}, poll=3600)
    live.stop()
    for _ in range(2):
        with live:
            with pytest.raises(RuntimeError):
                live.start()
            assert set(threading.enumerate()) > before
        assert set(threading.enumerate()) == before
    assert live.current.value["n"] == 1
