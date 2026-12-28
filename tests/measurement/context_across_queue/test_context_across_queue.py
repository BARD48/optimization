import asyncio
import threading

import pytest

from velopt.measurement import QueueTrace, parse_traceparent

GOOD = "00-" + "a" * 32 + "-" + "b" * 16 + "-01"


def make(**options):
    spans = []
    return QueueTrace(spans.append, **options), spans


def test_the_worker_spans_are_children_of_the_producer_span():
    now = [50.0]
    trace, spans = make(clock=lambda: now[0], timer=lambda: now[0])
    with trace.span("request") as producer:
        job = trace.carrier()
    now[0] = 57.0
    with trace.carry_trace(job, "work") as context:
        now[0] = 58.0
    wait, work = spans[1], spans[2]
    assert wait.name == "queue wait" and wait.start == 50.0 and wait.duration == 7.0
    assert work.name == "work" and work.duration == 1.0 and work.attempt == 1
    assert wait.parent_id == work.parent_id == producer.span_id
    assert wait.context.trace_id == work.context.trace_id == producer.trace_id
    assert len({producer.span_id, wait.context.span_id, context.span_id}) == 3
    assert trace.missing == trace.damaged == 0 and trace.carrier() == {}


def test_each_retry_is_a_child_of_its_own_and_waits_from_its_own_queueing():
    now = [0.0]
    trace, spans = make(clock=lambda: now[0])
    with trace.span("request") as producer:
        job = trace.carrier()
    for attempt in (1, 2, 3):
        now[0] += 10
        with trace.carry_trace(job, "work", attempt=attempt):
            pass
        job = trace.requeued(job)
    work = [s for s in spans if s.name == "work"]
    assert len({s.context.span_id for s in work}) == 3
    assert {s.parent_id for s in work} == {producer.span_id}
    assert [s.duration for s in spans if s.name == "queue wait"] == [10, 10, 10]


@pytest.mark.parametrize(
    "value",
    [
        GOOD.upper(),
        GOOD + " ",
        GOOD + "\n",
        GOOD[:-1],
        "01" + GOOD[2:],
        "00-" + "0" * 32 + "-" + "b" * 16 + "-01",
        "00-" + "a" * 32 + "-" + "0" * 16 + "-01",
        GOOD.replace("a", "g", 1),
        "",
        7,
        b"00",
    ],
)
def test_the_form_is_checked_strictly(value):
    assert parse_traceparent(value) is None
    trace, spans = make()
    with trace.carry_trace({"traceparent": value}, "work"):
        pass
    assert (trace.damaged, trace.missing) == (1, 0)
    assert [s.name for s in spans] == ["work"] and spans[0].parent_id is None


def test_a_missing_identity_starts_a_new_root_and_is_counted():
    trace, spans = make()
    for carrier in (None, {}, "not a mapping"):
        with trace.carry_trace(carrier, "work"):
            pass
    assert trace.missing == 3 and len({s.context.trace_id for s in spans}) == 3


def test_a_good_header_parses_and_round_trips():
    context = parse_traceparent(GOOD)
    assert context and context.header() == GOOD


@pytest.mark.parametrize("queued_at", ["soon", "nan", "inf", "-3", None, [1], "1e999"])
def test_a_damaged_queueing_time_only_loses_the_wait(queued_at):
    trace, spans = make()
    with trace.carry_trace({"traceparent": GOOD, "queued_at": queued_at}, "work"):
        pass
    assert [s.name for s in spans] == ["work"] and spans[0].context.trace_id == "a" * 32


def test_a_time_in_the_future_waits_zero():
    trace, spans = make(clock=lambda: 10.0)
    with trace.carry_trace({"traceparent": GOOD, "queued_at": "99"}, "work"):
        pass
    assert spans[0].duration == 0.0


def test_an_error_is_recorded_passed_on_and_the_context_restored():
    trace, spans = make()
    with trace.span("request"):
        before = trace.carrier()["traceparent"]
        with pytest.raises(KeyError), trace.carry_trace({}, "work"):
            raise KeyError
        assert trace.carrier()["traceparent"] == before
    assert spans[0].error == "KeyError" and spans[1].error is None
    with pytest.raises(ValueError, match="attempt"), trace.carry_trace({}, "w", attempt=0):
        pass


def test_tasks_and_threads_have_their_own_current_span():
    trace, spans = make()

    async def job(number):
        with trace.span(f"request-{number}") as context:
            await asyncio.sleep(0)
            assert parse_traceparent(trace.carrier()["traceparent"]) == context

    async def main():
        await asyncio.wait_for(asyncio.gather(*(job(n) for n in range(5))), 5)

    asyncio.run(main())
    seen = []
    with trace.span("outer"):
        thread = threading.Thread(target=lambda: seen.append(trace.carrier()))
        thread.start()
        thread.join(5)
    assert seen == [{}] and len({s.context.trace_id for s in spans}) == 6
