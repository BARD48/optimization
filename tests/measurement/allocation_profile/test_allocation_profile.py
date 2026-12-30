import inspect
import threading
import tracemalloc

import pytest

from velopt.measurement.allocation_profile import allocation_report, baseline


@pytest.fixture(autouse=True)
def tracer_is_left_alone():
    assert not tracemalloc.is_tracing()
    yield
    assert not tracemalloc.is_tracing()


def keep_blocks(count, size):
    return [bytearray(size) for _ in range(count)]


def test_a_known_allocation_is_found_at_its_line():
    report = allocation_report(lambda: keep_blocks(200, 5_000))
    source, first = inspect.getsourcelines(keep_blocks)
    line = first + next(i for i, text in enumerate(source) if "bytearray" in text)
    top = report.sites[0]
    assert (top.file, top.line) == (__file__, line)
    assert 200 * 5_000 <= top.size <= 200 * 5_200
    assert top.blocks >= 200
    assert top.size <= report.retained <= report.peak
    assert report.by_file()[__file__] >= top.size
    assert len(report.result) == 200


def test_passing_memory_shows_in_the_peak_only():
    report = allocation_report(lambda: len(bytearray(3_000_000)))
    assert report.result == 3_000_000
    assert report.peak >= 3_000_000
    assert report.retained < 20_000


def test_garbage_in_a_cycle_does_not_count_as_retained():
    def cycle():
        first = [bytearray(1_000_000)]
        first.append(first)

    report = allocation_report(cycle)
    assert report.peak >= 1_000_000 and report.retained < 20_000


def test_what_was_there_before_is_not_reported():
    tracemalloc.start()
    try:
        old = bytearray(2_000_000)
        report = allocation_report(lambda: bytearray(1_000))
        assert 1_000 <= report.retained < 50_000 and report.peak < 50_000
        assert all(site.size < 50_000 for site in report.sites)
        assert len(old) == 2_000_000
    finally:
        tracemalloc.stop()


def test_a_tracer_that_was_on_stays_on_with_its_settings():
    tracemalloc.start(7)
    try:
        allocation_report(lambda: None)
        assert tracemalloc.is_tracing() and tracemalloc.get_traceback_limit() == 7
    finally:
        tracemalloc.stop()


def test_an_exception_passes_through_and_the_tracer_is_restored():
    with pytest.raises(ZeroDivisionError):
        allocation_report(lambda: 1 / 0)
    assert not tracemalloc.is_tracing()


def test_a_traced_function_may_ask_for_a_report_itself():
    inner = []

    def outer():
        inner.append(allocation_report(lambda: bytearray(50_000)))
        assert tracemalloc.is_tracing()
        return bytearray(70_000)

    report = allocation_report(outer)
    assert inner[0].retained >= 50_000
    assert report.retained >= 120_000


def test_reports_of_several_threads_do_not_stop_each_others_tracer():
    sizes, found, start = [100_000, 200_000, 300_000, 400_000], {}, threading.Barrier(4)

    def one(size):
        start.wait(timeout=10)
        found[size] = allocation_report(lambda: bytearray(size)).retained

    threads = [threading.Thread(target=one, args=(size,)) for size in sizes]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=20)
        assert not thread.is_alive()
    # The other threads allocate and free a little of their own meanwhile, and that is counted.
    assert all(0.9 * size < found[size] < 1.5 * size for size in sizes)


def test_the_list_is_cut_at_top():
    def many():
        a = bytearray(5_000)
        b = bytearray(4_000)
        c = bytearray(3_000)
        return a, b, c

    report = allocation_report(many, top=2)
    assert [site.size // 1_000 for site in report.sites] == [5, 4]
    with pytest.raises(ValueError, match="top"):
        allocation_report(many, top=0)


def test_the_baseline_gives_the_same_result_and_a_smaller_figure():
    result, claimed = baseline.allocation_report(lambda: keep_blocks(50, 1_000))
    assert len(result) == 50 and claimed < 5_000
