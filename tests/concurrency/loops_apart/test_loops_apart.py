import asyncio
import subprocess
import sys

import pytest

from velopt.bench.virtual_time import run_virtual
from velopt.concurrency.loops_apart import LoopHost, SqliteLease, baseline, optimized


class Clock:
    now = 1000.0

    def __call__(self):
        return self.now


@pytest.fixture
def lease(tmp_path):
    made = []

    def make(owner, *, ttl=10.0, clock):
        made.append(SqliteLease(tmp_path / "l.db", "loops", ttl=ttl, owner=owner, clock=clock))
        return made[-1]

    yield make
    for item in made:
        item.close()


def test_one_holder_until_it_expires_or_is_released(lease):
    clock = Clock()
    a, b = lease("a", clock=clock), lease("b", clock=clock)
    assert a.hold() and not b.hold()
    clock.now += 9
    assert a.hold()
    clock.now += 9.9
    assert not b.hold()
    clock.now += 0.1
    assert b.hold() and not a.hold()
    a.release()
    assert not a.hold()
    b.release()
    assert a.hold()


def host_for(lease, steps, **options):
    loop = asyncio.get_running_loop()
    held = lease(options.pop("owner", "a"), clock=loop.time)
    host = LoopHost(held, **options)
    for name, step in steps.items():
        host.add(name, 1.0, step)
    return held, host


async def run_for(seconds, *hosts):
    stop = asyncio.Event()
    tasks = [asyncio.create_task(host.run(stop)) for host in hosts]
    await asyncio.sleep(seconds)
    stop.set()
    await asyncio.wait_for(asyncio.gather(*tasks), 5)


def test_only_one_of_two_hosts_does_rounds_and_one_takes_over(lease):
    async def main():
        rounds = []

        def step(who):
            async def one():
                rounds.append(who)

            return one

        _, first = host_for(lease, {"x": step("a")})
        _, second = host_for(lease, {"x": step("b")}, owner="b")
        await run_for(5.5, first, second)
        assert set(rounds) == {"a"} and len(rounds) == 6
        rounds.clear()
        await run_for(1.5, second)
        assert set(rounds) == {"b"}

    run_virtual(main(), strict=True)


def test_a_lost_lease_stops_the_loop_before_the_next_round(lease):
    async def main():
        loop = asyncio.get_running_loop()
        thief = lease("thief", ttl=1000, clock=lambda: loop.time() + 100)
        rounds = []

        async def step():
            rounds.append(1)
            if len(rounds) == 2:
                assert thief.hold()  # by its clock the lease has run out

        _, host = host_for(lease, {"x": step})
        await run_for(20, host)
        assert len(rounds) == 2

    run_virtual(main(), strict=True)


def test_a_long_round_keeps_the_lease(lease):
    async def main():
        other = lease("other", clock=asyncio.get_running_loop().time)
        seen = []

        async def step():
            await asyncio.sleep(35)
            seen.append(other.hold())

        _, host = host_for(lease, {"slow": step})
        await run_for(36, host)
        assert seen == [False]

    run_virtual(main(), strict=True)


def test_a_failing_loop_is_retried_a_bounded_number_of_times(lease):
    async def main():
        calls = {"bad": 0, "good": 0, "flaky": 0}

        def step(name, fails):
            async def one():
                calls[name] += 1
                if fails(calls[name]):
                    raise RuntimeError("boom")

            return one

        steps = {
            "bad": step("bad", lambda n: True),
            "good": step("good", lambda n: False),
            "flaky": step("flaky", lambda n: n % 2 == 0),
        }
        _, host = host_for(lease, steps, max_failures=3)
        await run_for(9.5, host)
        status = host.status()
        assert calls == {"bad": 3, "good": 10, "flaky": 10}
        assert status["bad"].given_up and status["bad"].last_error == "RuntimeError: boom"
        assert status["flaky"].rounds == 5 and not status["flaky"].given_up

    run_virtual(main(), strict=True)


def test_cancelling_the_host_releases_the_lease(lease):
    async def main():
        _, host = host_for(lease, {"x": asyncio.Event().wait})
        task = asyncio.create_task(host.run(asyncio.Event()))
        await asyncio.sleep(1)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        assert lease("b", clock=asyncio.get_running_loop().time).hold()

    run_virtual(main(), strict=True)


def test_it_does_the_same_rounds_as_loops_inside_one_server(lease):
    async def main():
        rounds = []
        stop = asyncio.Event()

        async def step():
            rounds.append(1)

        task = asyncio.create_task(baseline.loops_inside({"x": (1.0, step)}, stop))
        await asyncio.sleep(3.5)
        stop.set()
        await task
        inside, rounds[:] = len(rounds), []
        _, host = host_for(lease, {"x": step})
        await run_for(3.5, host)
        assert inside == len(rounds) == 4

    run_virtual(main(), strict=True)


def test_another_process_cannot_take_a_held_lease(tmp_path):
    path = tmp_path / "p.db"
    script = (
        "import importlib.util, sys\n"
        "spec = importlib.util.spec_from_file_location('m', sys.argv[1])\n"
        "m = importlib.util.module_from_spec(spec); sys.modules['m'] = m\n"
        "spec.loader.exec_module(m)\n"
        "lease = m.SqliteLease(sys.argv[2], 'loops', ttl=60)\n"
        "print(lease.hold()); lease.close()\n"
    )

    def child():
        done = subprocess.run(
            [sys.executable, "-c", script, optimized.__file__, str(path)],
            capture_output=True,
            text=True,
            timeout=30,
            check=True,
        )
        return done.stdout.strip()

    mine = SqliteLease(path, "loops", ttl=60)
    assert mine.hold()
    assert child() == "False"
    mine.release()
    assert child() == "True"
    mine.close()


@pytest.mark.parametrize("ttl", [0, -1, float("inf")])
def test_wrong_arguments(tmp_path, ttl):
    with pytest.raises(ValueError):
        SqliteLease(tmp_path / "w.db", "x", ttl=ttl)
    good = SqliteLease(tmp_path / "w.db", "x", ttl=1)
    with pytest.raises(ValueError):
        LoopHost(good, max_failures=0)
    host = LoopHost(good)
    with pytest.raises(ValueError):
        host.add("a", 0, asyncio.sleep)
    host.add("a", 1, asyncio.sleep)
    with pytest.raises(ValueError):
        host.add("a", 1, asyncio.sleep)
    good.close()
