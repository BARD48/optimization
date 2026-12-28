import logging
import random
import threading

import pytest

from velopt.reliability.dead_man_switch import ExpectedSigns, SignEvent
from velopt.reliability.dead_man_switch.benchmark import SUITE


class Watch:
    """An ``ExpectedSigns`` with a clock moved by hand and a list of its alerts."""

    def __init__(self, **options):
        self.now, self.events = 100.0, []
        self.signs = ExpectedSigns(self.events.append, clock=lambda: self.now, **options)

    def at(self, moment):
        self.now = 100.0 + moment
        self.signs.check()
        return [(event.name, event.kind, event.silent) for event in self.events]


def test_one_alert_when_a_sign_is_overdue_and_one_when_it_is_back():
    watch = Watch()
    watch.signs.expect("job", 10, grace=5)
    assert watch.at(15) == []  # the deadline itself is still in time
    assert watch.at(15.1) == [("job", "missing", pytest.approx(15.1))]
    assert len(watch.at(16)) == len(watch.at(1000)) == 1  # not again and again
    assert watch.signs.missing() == ["job"]
    assert watch.signs.sign("job")
    assert watch.events[1:] == [SignEvent("job", "back", 1000.0)]
    assert watch.signs.missing() == [] and watch.signs.sign("job")
    assert len(watch.events) == 2
    assert len(watch.at(1015)) == 2 and len(watch.at(1016)) == 3  # and it can go missing again


def test_regular_signs_keep_quiet():
    watch = Watch()
    watch.signs.expect("job", 10, grace=5)
    for moment in range(10, 1000, 14):
        assert watch.at(moment) == [] and watch.signs.sign("job")


def test_each_name_has_its_own_times():
    watch = Watch()
    watch.signs.expect("fast", 1)
    watch.signs.expect("slow", 100, grace=50)
    assert [name for name, *_ in watch.at(2)] == ["fast"]
    watch.signs.sign("fast")
    assert [(name, kind) for name, kind, _ in watch.at(151)] == [
        ("fast", "missing"),
        ("fast", "back"),
        ("fast", "missing"),
        ("slow", "missing"),
    ]


def test_a_start_gets_more_time_and_the_first_sign_ends_it():
    watch = Watch(startup_grace=60)
    watch.signs.expect("silent", 10)
    watch.signs.expect("quick", 10)
    assert watch.at(5) == []
    watch.signs.sign("quick")
    assert [name for name, *_ in watch.at(16)] == ["quick"]  # it was up, and then went away
    assert [name for name, *_ in watch.at(70)] == ["quick"]
    assert [name for name, *_ in watch.at(71)] == ["quick", "silent"]


def test_a_sign_from_the_past_does_not_count():
    watch = Watch()
    watch.signs.expect("job", 10)
    assert not watch.signs.sign("job", at=99.0)  # given before anybody expected it
    watch.at(8)
    assert watch.signs.sign("job", at=105.0)
    assert not watch.signs.sign("job", at=104.0)  # overtaken on its way
    assert len(watch.at(16)) == 1  # 105 + 10 is over
    # Newer than the last one, but too old to prove that the job is alive now.
    watch.now = 200.0
    assert watch.signs.sign("job", at=110.0)
    assert watch.signs.missing() == ["job"] and len(watch.events) == 1
    assert watch.signs.sign("job", at=195.0) and watch.signs.missing() == []
    assert watch.events[-1] == SignEvent("job", "back", 85.0)


def test_a_late_sign_does_not_delay_the_alert():
    watch = Watch()
    watch.signs.expect("job", 10)
    watch.now = 150.0
    watch.signs.sign("job", at=101.0)  # nobody has looked yet
    assert watch.at(50) == [("job", "missing", 49.0)]


def test_a_sign_from_the_future_counts_as_now():
    watch = Watch()
    watch.signs.expect("job", 10)
    assert watch.signs.sign("job", at=1e9)
    assert watch.at(10) == [] and len(watch.at(11)) == 1


def test_expecting_again_changes_the_times_but_hides_nothing():
    watch = Watch()
    watch.signs.expect("job", 10)
    watch.at(8)
    watch.signs.expect("job", 10)
    assert len(watch.at(11)) == 1
    watch.signs.expect("job", 10)
    assert watch.signs.missing() == ["job"] and len(watch.at(12)) == 1
    watch.signs.sign("job")
    watch.signs.expect("job", 20, grace=3)
    assert len(watch.at(12 + 23)) == 2 and len(watch.at(12 + 24)) == 3


def test_a_forgotten_name_is_quiet_and_unknown_ones_are_an_error():
    watch = Watch()
    watch.signs.expect("job", 10)
    watch.signs.forget("job")
    watch.signs.forget("job")
    assert watch.at(100) == []
    with pytest.raises(KeyError):
        watch.signs.sign("job")


def test_an_alert_that_could_not_be_sent_is_sent_later():
    down, sent, now = [True], [], [0.0]

    def alert(event):
        if down[0] and event.name == "a":
            raise ConnectionError("mail server")
        sent.append((event.name, event.kind))

    signs = ExpectedSigns(alert, clock=lambda: now[0])
    for name in "ab":
        signs.expect(name, 1)
    now[0] = 5.0
    with pytest.raises(ConnectionError):
        signs.check()
    assert sent == [("b", "missing")] and signs.missing() == ["b"]
    down[0] = False
    assert [event.name for event in signs.check()] == ["a"]
    down[0] = True
    with pytest.raises(ConnectionError):
        signs.sign("a")
    assert signs.missing() == ["a", "b"]
    down[0] = False
    assert signs.sign("a") and sent == [("b", "missing"), ("a", "missing"), ("a", "back")]


def test_alert_may_ask_back_and_the_default_writes_to_the_log(caplog):
    now, seen = [0.0], []
    signs = ExpectedSigns(lambda event: seen.append(signs.missing()), clock=lambda: now[0])
    signs.expect("job", 1)
    now[0] = 2.0
    signs.check()
    assert seen == [[]]
    signs = ExpectedSigns(clock=lambda: now[0])
    signs.expect("backup", 60)
    now[0] = 92.0
    with caplog.at_level(logging.INFO):
        signs.check()
        signs.sign("backup")
    assert [(record.levelname, record.getMessage()) for record in caplog.records] == [
        ("ERROR", "backup: no sign of life for 90.0 s"),
        ("INFO", "backup: back after 90.0 s"),
    ]


def test_alerts_alternate_whatever_happens():
    pick, watch = random.Random(8), Watch()
    names = ["a", "b", "c"]
    for name in names:
        watch.signs.expect(name, 5, grace=1)
    moment, last = 0.0, dict.fromkeys(names, 0.0)
    for _ in range(1500):
        moment += pick.choice([0, 0.5, 1, 7])
        watch.at(moment)
        for name in names:
            assert (name in watch.signs.missing()) == (moment - last[name] > 6)
        if pick.random() < 0.5:
            name = pick.choice(names)
            watch.signs.sign(name)
            last[name] = moment
    for name in names:
        kinds = [event.kind for event in watch.events if event.name == name]
        assert len(kinds) > 10 and kinds[::2] == ["missing"] * len(kinds[::2])
        assert kinds[1::2] == ["back"] * len(kinds[1::2])


def test_threads_cause_one_alert_between_them():
    watch, barrier = Watch(), threading.Barrier(4, timeout=5)
    watch.signs.expect("job", 1)
    watch.now += 10

    def look():
        barrier.wait()
        for _ in range(50):
            watch.signs.check()

    threads = [threading.Thread(target=look, daemon=True) for _ in range(4)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(5)
        assert not thread.is_alive()
    assert len(watch.events) == 1


def test_wrong_times_are_refused():
    with pytest.raises(ValueError, match="startup_grace"):
        ExpectedSigns(startup_grace=-1)
    signs = ExpectedSigns()
    for options in ({"interval": 0}, {"interval": 1, "grace": -1}):
        with pytest.raises(ValueError, match="interval"):
            signs.expect("job", **options)


def test_the_benchmark_shows_that_dead_jobs_are_noticed():
    day = SUITE.datasets["small"]()
    expected, result = (variant.run(day) for variant in SUITE.variants)
    assert SUITE.equivalent(expected, result) and expected.failing
    assert expected.silent == frozenset() and result.silent == frozenset(day.dying)
