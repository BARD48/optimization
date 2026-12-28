import random
import threading

import pytest

from velopt.measurement.underfill_counter import UnderfillCounter, baseline
from velopt.measurement.underfill_counter.benchmark import ASKED, LateFilterIndex


def refuse(limit):
    raise AssertionError("this search needs no check")


def test_a_search_with_enough_results_is_not_checked():
    counter = UnderfillCounter(sample=1)
    counter.record(10, 10, refuse)
    counter.record(10, 12, refuse)
    counter.record(0, 0, refuse)
    report = counter.report()
    assert (report.searches, report.short, report.checked) == (3, 0, 0)
    assert report.underfilled_estimate == 0


def test_left_out_matches_are_told_from_small_sets():
    counter = UnderfillCounter(sample=1)
    counter.record(10, 3, lambda limit: 3)  # there are only three
    assert counter.report().underfilled == 0
    counter.record(10, 3, lambda limit: 10)
    counter.record(10, 9, lambda limit: 500)  # a count that ignores its limit does no harm
    counter.record(10, 0, lambda limit: 4)
    counter.record(10, 5, lambda limit: 2)  # rows have gone in the meantime
    report = counter.report()
    assert (report.short, report.checked, report.underfilled) == (5, 5, 3)
    assert report.missing == 7 + 1 + 4


def test_the_count_is_told_where_to_stop():
    limits = []
    counter = UnderfillCounter(sample=1)
    for asked in (10, 3):
        counter.record(asked, 1, lambda limit: limits.append(limit) or limit)
    assert limits == [10, 3]


def test_the_first_short_search_and_then_each_nth_is_checked():
    counter, checked = UnderfillCounter(sample=4, max_checks=100), []
    for number in range(20):
        counter.record(5, 5, refuse)  # full searches do not move the sample
        counter.record(5, 1, lambda limit, number=number: checked.append(number) or 5)
    assert checked == [0, 4, 8, 12, 16]
    assert counter.report().underfilled_estimate == 20


def test_checks_are_limited_in_time():
    now = [100.0]
    counter = UnderfillCounter(sample=1, max_checks=3, per_seconds=60, clock=lambda: now[0])
    checks = []

    def search(times):
        for _ in range(times):
            counter.record(5, 1, lambda limit: checks.append(now[0]) or 5)

    search(10)
    now[0] += 59.0
    search(1)
    assert len(checks) == 3 and counter.report().skipped_checks == 8
    now[0] += 1.0
    search(5)
    assert len(checks) == 6 and counter.report().short == 16


def test_a_failing_check_is_counted_and_does_not_reach_the_search():
    counter = UnderfillCounter(sample=1)

    def broken(limit):
        raise TimeoutError("the count took too long")

    counter.record(10, 3, broken)
    report = counter.report()
    assert (report.failed_checks, report.checked, report.underfilled) == (1, 0, 0)
    assert report.underfilled_estimate is None  # nothing is known, which is not zero


def test_an_interrupt_is_not_swallowed():
    counter = UnderfillCounter(sample=1)

    def interrupted(limit):
        raise KeyboardInterrupt

    with pytest.raises(KeyboardInterrupt):
        counter.record(10, 3, interrupted)


def test_the_two_halves_do_the_same_as_record():
    counter = UnderfillCounter(sample=2)
    assert [counter.due(10, 3) for _ in range(4)] == [True, False, True, False]
    counter.checked(10, 3, 8)
    counter.checked(10, 3, None)
    report = counter.report()
    assert (report.checked, report.underfilled, report.missing, report.failed_checks) == (
        1,
        1,
        5,
        1,
    )


def test_the_results_are_the_same_with_and_without_the_counter():
    index, pick = LateFilterIndex(1_500), random.Random(2)
    counter, usual = UnderfillCounter(sample=3, max_checks=10_000), baseline.EmptyCounter()
    truth = 0
    for _ in range(1_500):
        start, group = index.query(pick)
        found = index.search(start, group, ASKED)
        copy = list(found)
        counter.record(ASKED, len(found), lambda limit, group=group: index.count(group, limit))
        usual.record(ASKED, len(found))
        assert found == copy
        truth += len(found) < index.count(group, ASKED)
    report = counter.report()
    assert report.searches == usual.searches == 1_500
    assert usual.empty < truth < report.short  # the alarm is too low, "short" is too high
    assert report.underfilled_estimate == pytest.approx(truth, rel=0.1)


def test_counts_of_many_threads_add_up():
    counter = UnderfillCounter(sample=5, max_checks=10_000)

    def work():
        for _ in range(500):
            counter.record(4, 1, lambda limit: 4)

    threads = [threading.Thread(target=work) for _ in range(4)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(30)
    report = counter.report()
    assert (report.searches, report.short, report.checked) == (2000, 2000, 400)
    assert report.missing == 1200 and report.underfilled_estimate == 2000


@pytest.mark.parametrize("settings", [{"sample": 0}, {"max_checks": 0}, {"per_seconds": 0}])
def test_impossible_settings_are_refused(settings):
    with pytest.raises(ValueError, match="must be"):
        UnderfillCounter(**settings)
