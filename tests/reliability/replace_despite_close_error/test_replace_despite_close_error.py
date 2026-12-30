import threading

import pytest

from velopt.reliability.replace_despite_close_error import HelperUnavailable, RenewingHelper
from velopt.reliability.replace_despite_close_error.baseline import CloseThenOpen


class Factory:
    def __init__(self):
        self.made, self.fail, self.closed, self.killed = 0, False, [], []

    def open(self):
        if self.fail:
            raise ConnectionError("nobody there")
        self.made += 1
        return self.made

    def close(self, helper):
        self.closed.append(helper)
        raise OSError("dead")


def closers():
    return [t for t in threading.enumerate() if t.name == "close-helper"]


def test_a_failing_close_does_not_block_the_replacement():
    f = Factory()
    with RenewingHelper(f.open, f.close, max_uses=2) as helper:
        assert [helper.call(lambda h: h) for _ in range(5)] == [1, 1, 2, 2, 3]
        assert [x.what for x in helper.failures] == ["close", "close"]
    assert f.closed == [1, 2, 3] and not closers()
    with pytest.raises(RuntimeError):
        helper.call(lambda h: h)


def test_the_baseline_stays_dead():
    f = Factory()
    old = CloseThenOpen(f.open, f.close, max_uses=1)
    assert old.call(lambda h: h) == 1
    for _ in range(3):
        with pytest.raises(OSError):
            old.call(lambda h: h)
    assert old.opened == 1


def test_a_hanging_close_is_killed_and_replaced():
    release = threading.Event()
    f = Factory()
    with RenewingHelper(
        f.open,
        lambda h: release.wait(5),
        kill=lambda h: (f.killed.append(h), release.set()),
        max_uses=1,
        close_timeout=0.02,
    ) as helper:
        assert [helper.call(lambda h: h) for _ in range(2)] == [1, 2]
        assert f.killed == [1] and helper.failures[0].what == "close timed out"
    assert not closers()


def test_only_one_helper_is_ever_closing():
    release, started = threading.Event(), []

    def close(h):
        started.append(h)
        release.wait(5)

    f = Factory()
    helper = RenewingHelper(f.open, close, max_uses=1, close_timeout=0.02)
    try:
        assert [helper.call(lambda h: h) for _ in range(4)] == [1, 2, 3, 4]
        assert started == [1] and len(closers()) == 1
        assert [x.what for x in helper.failures].count("abandoned") == 3
    finally:
        release.set()
        helper.close()
    for thread in closers():
        thread.join(5)


def test_broken_work_is_given_back_and_the_helper_replaced():
    f = Factory()

    def die(h):
        raise BrokenPipeError

    with RenewingHelper(f.open, f.close, broken=lambda e: isinstance(e, OSError)) as helper:
        with pytest.raises(BrokenPipeError):
            helper.call(die)
        assert helper.call(lambda h: h) == 2
        with pytest.raises(ZeroDivisionError):
            helper.call(lambda h: 1 / 0)
        assert helper.call(lambda h: h) == 2
        helper.renew()
        assert helper.call(lambda h: h) == 3


def test_a_failed_open_is_retried_after_a_pause():
    now = [0.0]
    f = Factory()
    with RenewingHelper(f.open, f.close, max_age=10, open_pause=5, clock=lambda: now[0]) as helper:
        assert helper.call(lambda h: h) == 1
        now[0], f.fail = 10, True
        with pytest.raises(HelperUnavailable) as failure:
            helper.call(lambda h: h)
        assert isinstance(failure.value.__cause__, ConnectionError)
        f.fail = False
        with pytest.raises(HelperUnavailable):
            helper.call(lambda h: h)
        now[0] += 5
        assert helper.call(lambda h: h) == 2


def test_many_threads():
    f = Factory()
    seen = []
    with RenewingHelper(f.open, f.close, max_uses=3) as helper:
        threads = [
            threading.Thread(target=lambda: seen.append(helper.call(lambda h: h)))
            for _ in range(12)
        ]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(5)
    assert sorted(seen) == [n for n in range(1, 5) for _ in range(3)]


@pytest.mark.parametrize(
    "options", [{"max_uses": 0}, {"max_age": 0}, {"close_timeout": -1}, {"open_pause": -1}]
)
def test_bad_options(options):
    with pytest.raises(ValueError):
        RenewingHelper(int, print, **options)
