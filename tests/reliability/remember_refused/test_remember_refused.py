import json
import os
import threading

import pytest

from velopt.reliability.remember_refused import RefusalMemory, Refused
from velopt.reliability.remember_refused.baseline import NoMemory

POLICY = {"max_bytes": 100, "types": ["pdf", "txt"]}


@pytest.fixture
def path(tmp_path):
    return tmp_path / "refused.json"


class Work:
    def __init__(self, error=None):
        self.error, self.calls = error, 0

    def __call__(self):
        self.calls += 1
        if self.error:
            raise self.error
        return "done"


def run(path, item, version, work, policy=POLICY, **options):
    with RefusalMemory(path, policy, **options) as memory:
        try:
            return memory.attempt(item, version, work)
        except Exception as error:
            return error


def test_a_refused_item_is_tried_once(path):
    work = Work(Refused("too large"))
    first, second = (run(path, "a", "v1", work) for _ in range(2))
    assert work.calls == 1
    assert (first.reason, first.remembered) == ("too large", False)
    assert (second.reason, second.remembered) == ("too large", True)


def test_a_new_version_or_another_policy_asks_again(path):
    work = Work(Refused("too large"))
    run(path, "a", "v1", work)
    run(path, "a", "v2", work)
    assert work.calls == 2
    run(path, "a", "v2", work)
    assert work.calls == 2
    run(path, "a", "v2", work, policy={**POLICY, "max_bytes": 200})
    assert work.calls == 3
    # The order of the policy's keys means nothing.
    run(path, "a", "v2", work, policy=dict(reversed(({**POLICY, "max_bytes": 200}).items())))
    assert work.calls == 3


def test_an_accepted_new_version_is_not_refused(path):
    run(path, "a", "v1", Work(Refused("no")))
    good = Work()
    assert run(path, "a", "v2", good) == run(path, "a", "v2", good) == "done"
    assert good.calls == 2


@pytest.mark.parametrize("error", [ConnectionError("lost"), TimeoutError(), ValueError("odd")])
def test_other_failures_are_not_remembered(path, error):
    work = Work(error)
    assert run(path, "a", "v1", work) is error and run(path, "a", "v1", work) is error
    assert work.calls == 2 and not path.exists()


def test_the_memory_is_bounded_and_drops_what_was_not_used(path):
    memory = RefusalMemory(path, POLICY, max_items=3)
    for item in "abc":
        memory.remember(item, "v", item)
    assert memory.reason("a", "v") == "a"  # used, so b is the oldest now
    memory.remember("d", "v", "d")
    assert len(memory) == 3
    assert [memory.reason(item, "v") for item in "abcd"] == ["a", None, "c", "d"]
    memory.save()
    assert len(RefusalMemory(path, POLICY)) == 3
    smaller = RefusalMemory(path, POLICY, max_items=1)
    assert len(smaller) == 1 and smaller.reason("d", "v") == "d"


def test_long_reasons_are_cut(path):
    memory = RefusalMemory(path, POLICY)
    memory.remember("a", "v", "x" * 10_000)
    assert len(memory.reason("a", "v")) == 200


@pytest.mark.parametrize(
    "content",
    [
        b"",
        b"{",
        b"\xff\xfe\x00",
        b"[]",
        b"null",
        b"{}",
        b'{"policy": 1}',
        b"[" * 100_000,
        json.dumps({"policy": json.dumps(POLICY, sort_keys=True), "items": [1]}).encode(),
        json.dumps({"policy": json.dumps(POLICY, sort_keys=True), "items": {"a": 1}}).encode(),
        json.dumps({"policy": json.dumps(POLICY, sort_keys=True), "items": {"a": ["v"]}}).encode(),
    ],
)
def test_a_damaged_file_is_an_empty_memory_that_can_be_used(path, content):
    path.write_bytes(content)
    memory = RefusalMemory(path, POLICY)
    assert len(memory) == 0
    memory.remember("a", "v", "no")
    memory.save()
    assert RefusalMemory(path, POLICY).reason("a", "v") == "no"


def test_a_failed_save_keeps_the_old_file_and_can_be_repeated(path, monkeypatch):
    memory = RefusalMemory(path, POLICY)
    memory.remember("a", "v", "no")
    memory.save()
    before = path.read_bytes()
    memory.remember("b", "v", "no")

    def full(*_):
        raise OSError("no space")

    with monkeypatch.context() as patch:
        patch.setattr(os, "replace", full)
        with pytest.raises(OSError, match="no space"):
            memory.save()
    assert path.read_bytes() == before and os.listdir(path.parent) == [path.name]
    memory.save()
    assert RefusalMemory(path, POLICY).reason("b", "v") == "no"


def test_nothing_is_written_when_nothing_changed(path):
    with RefusalMemory(path, POLICY) as memory:
        assert memory.reason("a", "v") is None
    assert not path.exists()
    memory.remember("a", "v", "no")
    memory.save()
    path.unlink()
    memory.save()
    assert not path.exists()


def test_threads_that_add_and_save_lose_nothing(path):
    memory, barrier = RefusalMemory(path, POLICY), threading.Barrier(4)
    errors = []

    def add(number):
        try:
            barrier.wait(10)
            for item in range(100):
                memory.remember(f"{number}/{item}", "v", "no")
                if item % 50 == 0:
                    memory.save()
        except Exception as error:
            errors.append(error)

    threads = [threading.Thread(target=add, args=(number,)) for number in range(4)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(20)
        assert not thread.is_alive()
    memory.save()
    assert errors == [] and len(RefusalMemory(path, POLICY)) == 400


def test_the_usual_way_and_wrong_settings(path):
    work = Work(Refused("no"))
    for _ in range(3):
        with pytest.raises(Refused):
            NoMemory().attempt("a", "v", work)
    assert work.calls == 3
    with pytest.raises(ValueError):
        RefusalMemory(path, POLICY, max_items=0)
