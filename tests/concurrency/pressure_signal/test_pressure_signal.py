import random
import sys
import threading

import pytest

from velopt.concurrency.pressure_signal import (
    StallShares,
    WaitPressure,
    baseline,
    parse_pressure,
    read_pressure,
)

FILE = """some avg10=12.50 avg60=3.00 avg300=0.75 total=81234567
full avg10=1.25 avg60=0.00 avg300=0.10 total=1000000
"""


class Clock:
    def __init__(self):
        self.now = 0.0

    def __call__(self):
        return self.now


def signal(share=None, **options):
    """A pressure with one resource, whose share the test can change through ``shares``."""
    clock, shares = Clock(), {"io": share}
    pressure = WaitPressure(
        resources=("io",), read=shares.__getitem__, clock=clock, **{"window": 10, **options}
    )
    return pressure, clock, shares


def test_the_format_of_the_file():
    found = parse_pressure(FILE)
    assert found["some"] == StallShares(0.125, 0.03, 0.0075, 81.234567)
    assert found["full"] == StallShares(0.0125, 0.0, 0.001, 1.0)


def test_older_kernels_have_no_line_for_full():
    assert set(parse_pressure(FILE.splitlines()[0])) == {"some"}


@pytest.mark.parametrize(
    "text",
    [
        "",
        "full avg10=1.00 avg60=0.00 avg300=0.00 total=0",
        "some avg10=1.00 avg60=0.00 total=0",
        "some avg10=x avg60=0.00 avg300=0.00 total=0",
        "some 1 2 3",
        "some avg10=1.00 avg60=0.00 avg300=0.00 total=",
        "\n",
    ],
)
def test_something_else_is_refused(text):
    with pytest.raises(ValueError):
        parse_pressure(text)


def test_reading_a_file_or_nothing(tmp_path):
    (tmp_path / "io").write_text(FILE)
    (tmp_path / "cpu").write_text("something else")
    (tmp_path / "memory").mkdir()
    shares = [read_pressure(name, root=tmp_path) for name in ("io", "cpu", "memory", "irq")]
    assert shares == [0.125, None, None, None]


def test_this_system_answers_with_a_share_or_nothing():
    for name in ("cpu", "io", "memory"):
        share = read_pressure(name)
        assert share is None or 0 <= share <= 1


def test_the_share_of_time_is_compared_with_the_limit():
    pressure, _, shares = signal(0.15, stalled=0.3)
    reading = pressure.check()
    assert (reading.strain, reading.pressed, reading.react) == (0.5, False, False)
    assert reading.stalls == {"io": 0.15} and reading.queue is None
    shares["io"] = 0.3
    assert pressure.check().pressed is True


def test_a_missing_signal_is_neutral_and_not_zero():
    pressure, clock, shares = signal(None)
    reading = pressure.check()
    assert (reading.strain, reading.pressed, reading.react) == (None, None, False)
    shares["io"] = 0.0
    assert pressure.check().pressed is False
    # with one signal missing, the other one still counts in full
    shares["io"] = None
    for clock.now in range(40):
        pressure.waited(0.0 if clock.now < 10 else 5.0)
    assert pressure.check().pressed is True


def test_the_worst_signal_counts():
    shares = {"cpu": 0.1, "io": 0.9, "memory": None}
    pressure = WaitPressure(stalled=0.3, read=shares.get, clock=Clock())
    assert pressure.check().strain == pytest.approx(3)


def test_a_standing_queue_is_noticed_and_a_burst_is_not():
    pressure, clock, _ = signal(extra_wait=0.1)
    seen = {}
    for clock.now in range(100):
        burst, standing = clock.now % 10 < 9, clock.now >= 50
        pressure.waited(3.0 if burst or standing else 0.02)
        seen[clock.now] = pressure.check().pressed
    assert all(seen[now] is None for now in range(20))  # nothing to compare with yet
    assert all(seen[now] is False for now in range(20, 60))
    assert all(seen[now] is True for now in range(60, 100))


def test_the_usual_delay_of_a_queue_is_no_pressure():
    pressure, clock, _ = signal(extra_wait=0.1)
    pick = random.Random(1)
    for clock.now in range(200):
        pressure.waited(2.0 + pick.uniform(0, 0.05))
    assert pressure.check().pressed is False
    assert pressure.check().queue < 0.05


def test_what_is_long_ago_is_no_longer_the_measure():
    pressure, clock, _ = signal(remember=3)
    seen = []
    for clock.now in range(100):
        pressure.waited(0.0 if clock.now < 20 else 1.0)
        seen.append(pressure.check().pressed)
    assert seen[30:50] == [True] * 20 and seen[50:] == [False] * 50


def test_a_window_without_entries_says_nothing():
    pressure, clock, _ = signal()
    for clock.now in range(40):
        pressure.waited(0.0 if clock.now < 10 else 5.0)
    assert pressure.check().pressed is True
    clock.now = 49.9
    assert pressure.check().pressed is True
    clock.now = 60.0
    assert pressure.check().pressed is None
    clock.now = 5000.0
    assert pressure.check().queue is None
    pressure.waited(0.0)
    clock.now = 9000.0
    assert pressure.check().queue is None


def test_one_reaction_in_each_window():
    pressure, clock, shares = signal(0.9)
    reactions = []
    for clock.now in range(35):
        reading = pressure.check()
        assert reading.pressed is True
        if reading.react:
            reactions.append(clock.now)
    assert reactions == [0, 10, 20, 30]
    shares["io"] = 0.0
    clock.now = 100
    assert not pressure.check().react
    shares["io"] = 0.9
    assert pressure.check().react


def test_threads_that_check_together_react_once():
    pressure, clock, _ = signal(0.9)
    start, reactions = threading.Barrier(8), []

    def work():
        start.wait(10)
        for _ in range(300):
            pressure.waited(1.0)
            if pressure.check().react:
                reactions.append(clock.now)

    before = sys.getswitchinterval()
    sys.setswitchinterval(1e-5)
    try:
        threads = [threading.Thread(target=work) for _ in range(8)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(20)
    finally:
        sys.setswitchinterval(before)
    assert reactions == [0.0]


def test_the_usual_way_looks_at_the_use_only():
    use = baseline.UseThreshold(lambda: 0.98)
    use.waited(0.0)
    assert use.check().pressed is True
    assert baseline.UseThreshold(lambda: 0.3).check().pressed is False


@pytest.mark.parametrize(
    "arguments",
    [{"stalled": 0}, {"stalled": 1.1}, {"extra_wait": 0}, {"window": 0}, {"remember": 1}],
)
def test_wrong_arguments(arguments):
    with pytest.raises(ValueError, match="must hold"):
        WaitPressure(**arguments)
