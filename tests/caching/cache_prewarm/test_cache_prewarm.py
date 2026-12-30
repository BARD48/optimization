import asyncio
import json
import os
import random

import pytest

from velopt.caching.cache_prewarm import Prewarmer
from velopt.caching.cache_prewarm.optimized import read_keys, write_keys


class Service:
    """A cache with a loader that can be held or made to fail, and a clock that sleeping moves."""

    def __init__(self, path):
        self.path = path
        self.now = 0.0
        self.cache = {}
        self.started = []  # (key, moment)
        self.running = self.most_running = 0
        self.broken = set()
        self.gate = asyncio.Event()
        self.gate.set()
        self.naps = asyncio.Queue()

    async def load(self, key):
        self.started.append((key, self.now))
        self.running += 1
        self.most_running = max(self.most_running, self.running)
        try:
            await self.gate.wait()
            if key in self.broken:
                raise ConnectionError(key)
            return self.cache.setdefault(key, key.upper())
        finally:
            self.running -= 1

    async def sleep(self, seconds):
        if seconds >= 100:  # the pause between two saves ends when the test says so
            await self.naps.get()
        else:
            until = self.now + seconds
            await asyncio.sleep(0)
            self.now = max(self.now, until)

    def warmer(self, **options):
        options = {"max_keys": 5, "per_second": 1000, **options}
        return Prewarmer(self.path, self.load, clock=lambda: self.now, sleep=self.sleep, **options)

    @property
    def keys(self):
        return [key for key, _ in self.started]


async def settle():
    for _ in range(6):
        await asyncio.sleep(0)


@pytest.fixture
def run(tmp_path):
    path = tmp_path / "keys.json"

    def start(scenario):
        problems = []

        async def main():
            asyncio.get_running_loop().set_exception_handler(lambda _, c: problems.append(c))
            await asyncio.wait_for(scenario(Service(path)), 10)
            await settle()
            assert asyncio.all_tasks() == {asyncio.current_task()}

        asyncio.run(main())
        assert problems == []
        assert [p.name for p in tmp_path.iterdir()] in ([], ["keys.json"])  # nothing left behind

    start.path = path
    return start


def test_the_most_used_keys_are_loaded_after_a_restart(run):
    async def before(service):
        async with service.warmer(max_keys=3) as warmer:
            await warmer.finished()
            assert warmer.loaded == 0 and service.started == []  # a cold start is no error
            for key in ["a"] * 2 + ["b"] * 5 + ["c"] + ["d"] * 3:
                warmer.used(key)

    async def after(service):
        async with service.warmer(max_keys=3) as warmer:
            await warmer.finished()
            assert service.keys == ["b", "d", "a"] and warmer.loaded == 3
            assert service.cache == {"a": "A", "b": "B", "d": "D"}

    run(before)
    run(after)


def test_the_file_holds_keys_and_nothing_else(run):
    async def scenario(service):
        async with service.warmer() as warmer:
            await warmer.finished()
            await service.load("k")
            warmer.used("k")

    run(scenario)
    assert json.loads(run.path.read_bytes()) == {"format": 1, "keys": ["k"]}


def test_the_start_waits_for_nothing(run):
    write_keys(run.path, ["a", "b"])

    async def scenario(service):
        service.gate.clear()
        async with service.warmer() as warmer:
            assert service.started == []
            warmer.used("x")  # requests are served meanwhile
            while len(service.started) < 2:
                await asyncio.sleep(0.001)
            assert warmer.loaded == 0
            service.gate.set()
            await warmer.finished()
            assert warmer.loaded == 2
            with pytest.raises(RuntimeError, match="already"):
                warmer.start()

    run(scenario)


def test_count_concurrency_and_rate_are_bounded(run):
    write_keys(run.path, [f"k{number}" for number in range(50)])

    async def scenario(service):
        async with service.warmer(max_keys=20, concurrency=3, per_second=10) as warmer:
            await warmer.finished()
            moments = [moment for _, moment in service.started]
            assert len(moments) == 20 and service.most_running <= 3
            assert moments == pytest.approx([number / 10 for number in range(20)])

    run(scenario)


def test_slow_loads_never_exceed_the_concurrency(run):
    write_keys(run.path, [f"k{number}" for number in range(10)])

    async def scenario(service):
        service.gate.clear()
        async with service.warmer(max_keys=10, concurrency=4) as warmer:
            while service.running < 4:
                await asyncio.sleep(0.001)
            await settle()
            assert service.running == 4 and len(service.started) == 4
            service.gate.set()
            await warmer.finished()
            assert service.most_running == 4 and warmer.loaded == 10

    run(scenario)


@pytest.mark.parametrize(
    "content",
    [
        b"",
        b"\xff\xfe",
        b'{"format": 1, "keys": ["a", "b',
        b'{"format": 1, "keys": ["a", 5]}',
        b'{"format": 1, "keys": "abc"}',
        b'{"format": 2, "keys": ["a"]}',
        b'{"keys": ["a"]}',
        b"[1, 2]",
        b"null",
        b"[" * 100_000,
        b'{"format": 1, "keys": ["' + b"x" * 100_000 + b'"]}',
    ],
)
def test_a_damaged_list_is_an_ordinary_cold_start(run, content):
    run.path.write_bytes(content)

    async def scenario(service):
        async with service.warmer() as warmer:
            await warmer.finished()
            assert service.started == [] and warmer.failed == 0
            warmer.used("new")

    run(scenario)
    assert read_keys(run.path, 5) == ["new"]


def test_a_folder_in_place_of_the_list_disturbs_nobody(tmp_path):
    async def main():
        async def load(key):
            raise AssertionError("nothing to load")

        async with Prewarmer(tmp_path, load) as warmer:
            await asyncio.wait_for(warmer.finished(), 5)
            warmer.used("a")
            assert await warmer.save() is False

    asyncio.run(main())
    assert list(tmp_path.iterdir()) == []


def test_keys_that_fail_are_skipped_and_not_carried_on(run):
    write_keys(run.path, ["gone", "a", "b"])

    async def scenario(service):
        service.broken = {"gone"}
        async with service.warmer() as warmer:
            await warmer.finished()
            assert (warmer.loaded, warmer.failed) == (2, 1)

    run(scenario)
    assert read_keys(run.path, 5) == ["a", "b"]


def test_a_load_that_hangs_is_given_up(run):
    write_keys(run.path, ["a"])

    async def scenario(service):
        service.gate.clear()
        async with service.warmer(load_timeout=0.01) as warmer:
            await warmer.finished()
            assert (warmer.loaded, warmer.failed, service.running) == (0, 1, 0)

    run(scenario)


def test_a_quick_restart_does_not_lose_the_list(run):
    write_keys(run.path, ["a", "b", "c"])

    async def closed_at_once(service):
        async with service.warmer():
            await asyncio.sleep(0)

    async def closed_while_loading(service):
        service.gate.clear()
        async with service.warmer(concurrency=2) as warmer:
            while service.running < 2:
                await asyncio.sleep(0.001)
            warmer.used("c")
        assert service.running == 0

    run(closed_at_once)
    assert read_keys(run.path, 5) == ["a", "b", "c"]
    run(closed_while_loading)
    assert read_keys(run.path, 5) == ["c", "a", "b"]


def test_it_saves_now_and_then_and_forgets_what_is_not_used_any_more(run):
    write_keys(run.path, ["old"])

    async def scenario(service):
        async with service.warmer() as warmer:
            await warmer.finished()
            seen = []
            for _ in range(3):
                warmer.used("now")
                service.naps.put_nowait(None)
                before = warmer._saved
                while warmer._saved == before:
                    await asyncio.sleep(0.001)
                await settle()
                seen.append(read_keys(run.path, 5))
            assert seen == [["now", "old"], ["now"], ["now"]]

    run(scenario)


def test_a_failed_write_leaves_the_old_list_and_no_temporary_file(run, monkeypatch):
    write_keys(run.path, ["a"])

    async def scenario(service):
        async with service.warmer() as warmer:
            await warmer.finished()
            warmer.used("b")
            with monkeypatch.context() as patch:

                def refuse(*_):
                    raise PermissionError("in use")

                patch.setattr(os, "replace", refuse)
                assert await warmer.save() is False
            assert read_keys(run.path, 5) == ["a"]
            assert await warmer.save() is True
            assert read_keys(run.path, 5) == ["b", "a"]

    run(scenario)


def test_the_number_of_counted_keys_is_bounded(run):
    async def scenario(service):
        async with service.warmer(max_keys=5) as warmer:
            await warmer.finished()
            for number in range(5000):
                warmer.used(f"once {number}")
                if number % 3 == 0:
                    warmer.used("often")
                assert len(warmer._uses) <= 150
            warmer.used("x" * 1001)
            warmer.used("ğ\ud800\n")

    run(scenario)
    keys = read_keys(run.path, 200)
    assert keys[0] == "often" and len(keys) == 5


def test_any_text_can_be_a_key(tmp_path):
    pick = random.Random(8)
    keys = ["", "\ud800", '"\\\n', "🙂" * 1000] + [
        "".join(chr(pick.randrange(1, 0x3000)) for _ in range(20)) for _ in range(50)
    ]
    write_keys(tmp_path / "k", keys)
    assert read_keys(tmp_path / "k", 100) == keys
    assert read_keys(tmp_path / "k", 1) == []  # larger than one key can be: not our file
    write_keys(tmp_path / "k", ["a", "b", "a", "c"])
    assert read_keys(tmp_path / "k", 2) == ["a", "b"]


def test_closing_without_a_start_or_twice_is_harmless(run):
    async def scenario(service):
        warmer = service.warmer()
        warmer.used("a")
        assert await warmer.save() is False
        await warmer.aclose()
        assert not run.path.exists()
        warmer.start()
        await warmer.finished()
        await warmer.aclose()
        await warmer.aclose()
        assert read_keys(run.path, 5) == ["a"]

    run(scenario)


@pytest.mark.parametrize(
    "options",
    [
        {"max_keys": 0},
        {"concurrency": 0},
        {"per_second": 0},
        {"load_timeout": 0},
        {"save_every": 0},
    ],
)
def test_wrong_options_are_refused(options):
    with pytest.raises(ValueError, match=next(iter(options))):
        Prewarmer("keys.json", None, **options)
