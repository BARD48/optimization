import random
from collections import Counter

import pytest

from velopt.measurement.durations_from_events import EventSpan, LifeEvent, pair_events
from velopt.measurement.durations_from_events.baseline import MemoryTimer


def spans(*events, **options):
    return list(pair_events(events, **options))


def test_a_span_lives_through_a_restart_that_kills_the_timer():
    events = [LifeEvent("job", "start", 5.0), LifeEvent("job", "end", 65.0)]
    assert spans(*events) == [EventSpan("job", "done", 5.0, 65.0, 60.0)]
    before, after = MemoryTimer(), MemoryTimer()
    before.start("job", 5.0)
    after.end("job", 65.0)
    assert before.durations == after.durations == []


def test_no_events_and_no_time_at_all():
    assert spans() == [] == spans(now=5.0)
    assert spans(("a", "start", 7.0), ("a", "end", 7.0))[0][1:] == ("done", 7.0, 7.0, 0.0)


def test_a_clock_that_steps_back_is_reported_with_its_negative_value():
    assert spans(("a", "start", 100.0), ("a", "end", 97.5)) == [
        EventSpan("a", "backwards", 100.0, 97.5, -2.5)
    ]


def test_missing_ends_are_open_with_their_age():
    events = [
        ("old", "start", 10.0),
        ("new", "start", 40.0),
        ("x", "start", 1.0),
        ("x", "end", 50.0),
    ]
    assert [(s.key, s.outcome, s.seconds) for s in spans(*events, now=100.0)] == [
        ("x", "done", 49.0),
        ("old", "open", 90.0),
        ("new", "open", 60.0),
    ]
    assert [s.seconds for s in spans(*events)[1:]] == [40.0, 10.0]  # up to the latest event
    assert spans(("a", "start", 10.0), now=8.0)[0].seconds == -2.0  # not hidden either


def test_a_second_start_ends_the_first_attempt_without_a_duration():
    found = spans(("a", "start", 1.0), ("b", "start", 2.0), ("a", "start", 5.0), ("a", "end", 6.0))
    assert found == [
        EventSpan("a", "restarted", 1.0, None, None),
        EventSpan("a", "done", 5.0, 6.0, 1.0),
        EventSpan("b", "open", 2.0, None, 4.0),
    ]


def test_the_same_start_stored_twice_is_a_duplicate_and_changes_nothing():
    found = spans(("a", "start", 1.0), ("a", "start", 1.0), ("a", "end", 4.0))
    assert [(s.outcome, s.seconds) for s in found] == [("duplicate", None), ("done", 3.0)]


def test_an_end_without_a_start_and_a_second_end():
    found = spans(("x", "end", 3.0), ("a", "start", 1.0), ("a", "end", 4.0), ("a", "end", 4.0))
    assert [(s.key, s.outcome) for s in found] == [
        ("x", "unstarted"),
        ("a", "done"),
        ("a", "unstarted"),
    ]
    assert found[0] == EventSpan("x", "unstarted", None, 3.0, None)


def test_nested_keys_are_paired_each_for_itself():
    whole, part = ("job",), ("job", "part")
    found = spans(
        (whole, "start", 0.0), (part, "start", 1.0), (whole, "end", 5.0), (None, "start", 6.0)
    )
    assert [(s.key, s.outcome, s.seconds) for s in found] == [
        (whole, "done", 5.0),
        (part, "open", 5.0),
        (None, "open", 0.0),  # any hashable key
    ]


def test_the_number_of_open_spans_is_limited_and_the_oldest_are_named():
    events = [(number, "start", float(number)) for number in range(10)]
    found = spans(*events, (0, "end", 20.0), (9, "end", 20.0), max_open=3)
    assert Counter(s.outcome for s in found) == {"dropped": 7, "unstarted": 1, "done": 1, "open": 2}
    assert [s.key for s in found if s.outcome == "dropped"] == list(range(7))
    # A restart makes a span young again and takes no second place.
    found = spans(*[(k, "start", float(n)) for n, k in enumerate("abcad")], max_open=3)
    assert [(s.key, s.outcome) for s in found[:2]] == [("a", "restarted"), ("b", "dropped")]


def test_spans_come_as_soon_as_they_are_known():
    read = []

    def source():
        for event in [("a", "start", 1.0), ("a", "end", 2.0), ("b", "start", 3.0)]:
            read.append(event[0])
            yield event

    found = pair_events(source())
    assert read == []
    assert next(found).key == "a" and read == ["a", "a"]
    found.close()


@pytest.mark.parametrize("seed", range(6))
def test_random_histories_agree_with_a_search_through_the_log(seed):
    pick, clock, events = random.Random(seed), 0.0, []
    for _ in range(400):
        clock += pick.choice((0.0, 0.5, 2.0, -1.0))
        events.append(LifeEvent(pick.randrange(12), pick.choice(("start", "end")), clock))
    found = spans(*events)

    expected = Counter()
    for place, (key, kind, at) in enumerate(events):
        same = [e for e in events[:place] if e.key == key]
        # The start that counts at this place: the last one after the last end.
        starts = []
        for event in same:
            starts = [*starts, event] if event.kind == "start" else []
        if kind == "end":
            if starts:
                seconds = at - starts[-1].at
                expected[key, "done" if seconds >= 0 else "backwards", seconds] += 1
            else:
                expected[key, "unstarted", None] += 1
        elif starts:
            expected[key, "duplicate" if starts[-1].at == at else "restarted", None] += 1
    actual = Counter((s.key, s.outcome, s.seconds) for s in found if s.outcome != "open")
    assert actual == expected
    # Nothing disappears: each start has one span, and each end has one.
    outcomes = Counter(s.outcome for s in found)
    kinds = Counter(event.kind for event in events)
    assert sum(outcomes.values()) - outcomes["unstarted"] == kinds["start"]
    assert outcomes["done"] + outcomes["backwards"] + outcomes["unstarted"] == kinds["end"]


def test_wrong_input_is_refused():
    with pytest.raises(ValueError, match="start or end, not 'stop'"):
        spans(("a", "stop", 1.0))
    with pytest.raises(ValueError, match="time of 'a' is not a number"):
        spans(("a", "start", float("nan")))
    with pytest.raises(ValueError, match="max_open"):
        pair_events([], max_open=0)  # at the call, not at the first span
