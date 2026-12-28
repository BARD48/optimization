import itertools
import tracemalloc

import pytest

from velopt.measurement.free_when_off import SpanRecord, Tracer, baseline


@pytest.fixture
def records():
    return []


def traced(tracer, values):
    with tracer.span("total", count=len(values)) as span:
        result = sum(values)
        span.set("result", result)
    return result


def test_off_hands_out_one_shared_span():
    tracer = Tracer()
    first, second = tracer.span("a"), tracer.span("b", size=1)
    assert first is second and not tracer.enabled
    with first as inner:
        assert inner is first
        inner.set("x", 1)


def test_off_never_calls_an_attribute():
    def forbidden():
        raise AssertionError("nobody asked")

    tracer = Tracer()
    with tracer.span("a", costly=forbidden) as span:
        span.set("more", forbidden)
    assert tracer.lost == 0


def test_off_creates_no_objects_that_stay():
    tracer = Tracer()
    tracer.span("warm")
    tracemalloc.start()
    try:
        before = tracemalloc.get_traced_memory()[0]
        tracemalloc.reset_peak()
        for _ in itertools.repeat(None, 1000):
            with tracer.span("a"):
                pass
        now, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    assert now - before < 1000 and peak - before < 2000


def test_a_record_holds_what_happened(records):
    clock = itertools.count(10, 5)
    tracer = Tracer(records.append, clock=lambda: next(clock))
    with tracer.span("load", table="t", rows=lambda: 7) as span:
        span.set("late", lambda: "yes")
    assert records == [SpanRecord("load", 10, 5, {"table": "t", "rows": 7, "late": "yes"}, None)]


@pytest.mark.parametrize("on", [False, True])
def test_the_traced_code_behaves_the_same(records, on):
    tracer = Tracer(records.append if on else None)
    assert traced(tracer, [1, 2, 3]) == 6
    with pytest.raises(TypeError, match="unsupported"):
        traced(tracer, [1, None])
    assert [(r.attributes, r.error) for r in records] == (
        [({"count": 3, "result": 6}, None), ({"count": 2}, "TypeError")] if on else []
    )


def test_attributes_are_worked_out_at_the_end_of_the_span(records):
    seen = []
    with Tracer(records.append).span("a", length=lambda: len(seen)):
        seen.append(1)
    assert records[0].attributes == {"length": 1}


def test_a_failing_attribute_or_exporter_does_no_harm(records):
    tracer = Tracer(records.append)
    with tracer.span("a", broken=lambda: 1 / 0):
        result = 5
    assert result == 5 and records == [] and tracer.lost == 1

    def broken(record):
        raise OSError("disk full")

    tracer.export = broken
    assert traced(tracer, [1, 2]) == 3 and tracer.lost == 2
    with pytest.raises(KeyError), tracer.span("b"):
        raise KeyError("the traced code's own")
    assert tracer.lost == 3


def test_it_can_be_switched_while_running(records):
    tracer = Tracer()
    with tracer.span("began while off"):
        tracer.export = records.append
    with tracer.span("began while on"):
        tracer.export = None
    with tracer.span("off again"):
        pass
    assert [record.name for record in records] == ["began while on"]


def test_an_attribute_may_have_any_name(records):
    with Tracer(records.append).span("a", name="n", self="s"):
        pass
    assert records[0].attributes == {"name": "n", "self": "s"}


def test_the_baseline_exports_the_same_and_builds_always(records):
    eager = baseline.EagerTracer()
    with eager.span("a", size=1):
        pass
    assert eager.built == 1
    eager.export = records.append
    with pytest.raises(KeyError), eager.span("b", size=2):
        raise KeyError("x")
    assert (records[0].name, records[0].attributes, records[0].error) == (
        "b",
        {"size": 2},
        "KeyError",
    )
