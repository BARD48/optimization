import json
import os
import threading

import pytest

from velopt.reliability.persisted_limits import LearnedState
from velopt.reliability.persisted_limits.benchmark import SUITE

CEILINGS = {"size": 1000, "rate": 50.0}


class Clock:
    now = 1_000_000.0

    def __call__(self):
        return self.now


@pytest.fixture
def clock():
    return Clock()


@pytest.fixture
def start(tmp_path, clock):
    def make(instance="a", ceilings=CEILINGS, folder=tmp_path / "state"):
        return LearnedState(folder, instance, ceilings, ttl=100, clock=clock)

    return make


def test_a_lesson_survives_a_restart_until_it_expires(start, clock):
    state = start()
    assert state.get("size") == 1000
    assert state.learn("size", 300) == 300
    assert start().get("size") == 300 and start().get("rate") == 50.0
    clock.now += 99.9
    assert state.get("size") == start().get("size") == 300
    clock.now += 0.1
    assert state.get("size") == start().get("size") == 1000


def test_an_instance_may_loosen_its_own_lesson_but_not_that_of_another(start):
    a, b = start("a"), start("b")
    a.learn("size", 300)
    assert b.get("size") == 1000  # not read yet
    b.refresh()
    assert b.get("size") == 300
    assert b.learn("size", 700) == 300  # kept, but a's is stricter
    assert a.learn("size", 500) == 500
    a.refresh()
    b.refresh()
    assert a.get("size") == b.get("size") == 500
    a.learn("size", 900)
    b.refresh()
    assert b.get("size") == 700
    assert start("c").get("size") == 700


def test_the_ceiling_is_never_exceeded(start, tmp_path):
    state = start()
    assert state.learn("size", 5000) == 1000
    state.learn("size", 800)
    # The ceiling was lowered since the lesson was written.
    assert start(ceilings={"size": 600}).get("size") == 600
    # A file that promises more than the ceiling, by hand or from an older configuration.
    (tmp_path / "state" / "other.json").write_text(json.dumps({"size": [10**9, 1_000_050.0]}))
    assert start("c", ceilings={"size": 1000}).get("size") == 800


@pytest.mark.parametrize(
    "content",
    [
        b"",
        b"{",
        b"[]",
        b"7",
        b"null",
        b"\xff\xfe\x00",
        b"[" * 100_000,
        b'{"size": 5}',
        b'{"size": [5]}',
        b'{"size": null}',
        b'{"size": ["5", 1000050]}',
        b'{"size": [true, 1000050]}',
        b'{"size": [NaN, 1000050]}',
        b'{"size": [-5, 1000050]}',
        b'{"size": [0, 1000050]}',
        b'{"size": [5, 999999]}',  # expired
        b'{"size": [5, 1000101]}',  # from the future
        b'{"size": [5, 1e999]}',
        b'{"other": [5, 1000050]}',
    ],
)
def test_what_is_damaged_or_stale_is_ignored(start, tmp_path, content):
    folder = tmp_path / "state"
    folder.mkdir()
    for name in ("a.json", "b.json"):  # as its own file and as that of another
        (folder / name).write_bytes(content)
    state = start("a")
    assert state.get("size") == 1000
    assert state.learn("size", 400) == 400 and state.problem is None
    assert start("a").get("size") == 400


def test_one_damaged_lesson_does_not_hide_the_others(start, tmp_path):
    folder = tmp_path / "state"
    folder.mkdir()
    (folder / "b.json").write_text('{"size": ["x", 1000050], "rate": [7, 1000050]}')
    state = start("a")
    assert (state.get("size"), state.get("rate")) == (1000, 7)


def test_without_a_usable_folder_it_works_in_memory(start, tmp_path):
    (tmp_path / "file").write_text("not a folder")
    state = start(folder=tmp_path / "file" / "state")
    assert state.learn("size", 300) == 300 and state.get("size") == 300
    assert isinstance(state.problem, OSError)
    state.refresh()
    assert state.get("size") == 300


def test_a_failed_write_leaves_the_old_file_and_is_tried_again(start, tmp_path, monkeypatch):
    state = start()
    state.learn("size", 500)
    before = (tmp_path / "state" / "a.json").read_bytes()

    def full(*arguments):
        raise OSError("no space")

    monkeypatch.setattr(os, "replace", full)
    assert state.learn("size", 200) == 200 and "no space" in str(state.problem)
    assert (tmp_path / "state" / "a.json").read_bytes() == before
    monkeypatch.undo()
    assert start().get("size") == 500
    state.learn("size", 200)  # the same value again, but it is not on the disk yet
    assert state.problem is None and start().get("size") == 200


def test_the_same_lesson_is_written_once_until_half_its_time_is_over(start, clock, monkeypatch):
    writes, replace = [], os.replace
    monkeypatch.setattr(os, "replace", lambda *names: (writes.append(1), replace(*names)))
    state = start()
    for _ in range(50):
        state.learn("size", 300)
    assert len(writes) == 1
    clock.now += 50
    state.learn("size", 300)
    assert len(writes) == 2
    clock.now += 80
    assert start().get("size") == 300


def test_files_of_instances_long_gone_are_deleted(start, tmp_path, clock):
    start("gone").learn("size", 10)
    start("quiet").learn("size", 20)
    folder = tmp_path / "state"
    clock.now += 201
    os.utime(folder / "gone.json", (clock.now - 201, clock.now - 201))
    os.utime(folder / "quiet.json", (clock.now - 150, clock.now - 150))
    assert start("a").get("size") == 1000
    assert [file.name for file in folder.iterdir()] == ["quiet.json"]


def test_threads_can_learn_and_read_at_once(start):
    state, errors = start(ceilings={str(n): 1000 for n in range(4)}), []

    def work(name):
        try:
            for value in range(1, 8):
                assert state.learn(name, value) == value
                state.refresh()
        except Exception as error:
            errors.append(error)

    threads = [threading.Thread(target=work, args=(str(n),), daemon=True) for n in range(4)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(10)
        assert not thread.is_alive()
    assert errors == []
    again = start(ceilings={str(n): 1000 for n in range(4)})
    assert [again.get(str(n)) for n in range(4)] == [7] * 4


def test_wrong_arguments(start, tmp_path):
    for instance in ("", "../b", "a/b", ".hidden", "x" * 101, "a\n"):
        with pytest.raises(ValueError, match="instance"):
            start(instance)
    with pytest.raises(ValueError, match="ceiling"):
        start(ceilings={"size": 0})
    with pytest.raises(ValueError, match="ttl"):
        LearnedState(tmp_path, "a", {}, ttl=0)
    state = start()
    for value in (0, -1, float("nan"), float("inf"), True, "5", None):
        with pytest.raises(ValueError, match="positive"):
            state.learn("size", value)
    for call in (lambda: state.get("unknown"), lambda: state.learn("unknown", 1)):
        with pytest.raises(KeyError):
            call()


def test_the_benchmark_shows_fewer_refusals():
    load = SUITE.datasets["small"]()
    expected, result = (variant.run(load) for variant in SUITE.variants)
    assert SUITE.equivalent(expected, result)
    assert expected.refused == load.restarts * result.refused > 0
