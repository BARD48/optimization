import random

import pytest

from velopt.concurrency.judged_end_of_input import CompleteInput, EndOfInput, Question, baseline

TIMES = {
    "quiet": 300,
    "minimum": 500,
    "again": 1200,
    "long_quiet": 3000,
    "maximum": 9000,
    "judge_limit": 800,
}


def make(**options):
    return EndOfInput(**{**TIMES, **options})


def question(end, now):
    step = end.poll(now)
    assert isinstance(step, Question)
    return step


def test_a_yes_closes_but_not_before_the_minimum_pause():
    end = make()
    end.add("open the door", 0)
    assert end.poll(299) is None and end.next_due() == 300
    end.answer(question(end, 300), True, 350)
    assert end.poll(499) is None and end.next_due() == 500
    assert end.poll(500) == CompleteInput(("open the door",), "judged")
    assert end.poll(9000) is None and end.next_due() is None and end.flush() is None


def test_a_no_is_asked_again_once_and_then_the_long_limit_closes():
    end = make()
    end.add("open the", 0)
    end.answer(question(end, 300), False, 400)
    assert end.poll(1199) is None
    end.answer(question(end, 1200), False, 1300)
    assert end.next_due() == 3000
    assert end.poll(2999) is None
    assert end.poll(3000) == CompleteInput(("open the",), "quiet")


def test_new_input_reopens_and_the_old_verdict_is_ignored():
    end = make()
    end.add("call", 0)
    old = question(end, 300)
    end.answer(old, True, 350)
    end.add("Ann", 400)
    end.answer(old, True, 450)
    assert end.poll(600) is None
    new = question(end, 700)
    assert new.pause > old.pause and new.pieces == ("call", "Ann")
    end.answer(old, True, 750)
    assert end.poll(900) is None


def test_small_fragments_never_close_and_are_not_lost():
    end = make(min_size=5)
    end.add("um", 0)
    assert end.poll(10**9) is None and end.next_due() is None
    end.add("yes", 10**9)
    assert end.poll(10**9 + 3000) == CompleteInput(("um", "yes"), "quiet")
    end.add("a", 10**10)
    assert end.flush() == CompleteInput(("a",), "flush")


def test_the_maximum_closes_input_that_never_pauses():
    end = make()
    now, closed = 0, []
    while now <= 20000:
        end.add("x", now)
        for _ in range(2):
            if isinstance(step := end.poll(now + 100), CompleteInput):
                closed.append(step)
        now += 200
    assert [c.reason for c in closed] == ["maximum", "maximum"]
    rest = end.flush()
    pieces = sum(len(c.pieces) for c in closed) + (len(rest.pieces) if rest else 0)
    assert pieces == 101


def test_a_judge_that_keeps_failing_is_switched_off_for_a_while():
    end = make(failures=2, off_for=10000)
    end.add("a", 0)
    end.answer(question(end, 300), None, 310)
    assert end.poll(1200) is not None  # second question, never answered
    assert end.poll(1999) is None and end.poll(2000) is None
    assert end.judge_off(2000)
    assert isinstance(end.poll(3000), CompleteInput)
    end.add("b", 4000)
    assert end.poll(4300) is None and end.next_due() == 7000
    assert isinstance(end.poll(7000), CompleteInput)
    end.add("c", 13000)
    third = question(end, 13300)
    end.answer(third, None, 13400)
    assert end.judge_off(13400)  # one failure is enough after the break


def test_a_good_answer_forgives_earlier_failures():
    end = make(failures=2)
    for turn, verdict in enumerate([None, True, None]):
        end.add("a", turn * 10000)
        end.answer(question(end, turn * 10000 + 300), verdict, turn * 10000 + 400)
        assert not end.judge_off(turn * 10000 + 400)
        end.poll(turn * 10000 + 9000)


def test_a_late_answer_is_ignored():
    end = make()
    end.add("a", 0)
    asked = question(end, 300)
    end.answer(asked, True, 1100)
    assert not isinstance(end.poll(1100), CompleteInput)


def expected(timeline, script):
    """The same rules worked out pause by pause, without the machine."""
    inputs, held, began = [], [], None
    for index, (at, piece) in enumerate(timeline):
        held.append(piece)
        if began is None and sum(map(len, held)) >= 3:
            began = at
        following = timeline[index + 1][0] if index + 1 < len(timeline) else float("inf")
        if began is None:
            continue
        close, reason = at + 3000, "quiet"
        free = at + 300
        for attempt, (verdict, latency) in enumerate(script[index]):
            ask = free if attempt == 0 else max(at + 1200, free)
            if ask >= min(close, following, began + 9000):
                break
            answered = ask + latency
            if latency < 800 and verdict:
                yes = max(answered, at + 500)
                if yes <= close:
                    close, reason = yes, "judged"
                break
            free = ask + min(latency, 800)
        if began + 9000 <= close:
            close, reason = began + 9000, "maximum"
        if close <= following:
            inputs.append((close, tuple(held), reason))
            held, began = [], None
    return inputs, tuple(held)


def drive(timeline, script):
    end = make(min_size=3, failures=10**6)
    inputs, pending, now = [], [], 0
    numbers = {}  # pause number -> index of the piece that began it

    def until(limit):
        nonlocal now
        while True:
            step = end.poll(now)
            if isinstance(step, CompleteInput):
                inputs.append((now, step.pieces, step.reason))
            elif step is not None:
                index = numbers[step.pause]
                attempt = sum(1 for _, q, _ in asked if q.pause == step.pause)
                verdict, latency = script[index][attempt]
                asked.append((now, step, verdict))
                pending.append((now + latency, len(asked), step, verdict))
                pending.sort(key=lambda item: item[:2])
            else:
                due = end.next_due()
                if pending and pending[0][0] <= limit and (due is None or pending[0][0] < due):
                    now, _, asked_question, verdict = pending.pop(0)
                    end.answer(asked_question, verdict, now)
                elif due is not None and due <= limit:
                    now = due
                else:
                    return

    asked = []
    for index, (at, piece) in enumerate(timeline):
        until(at)
        now = at
        end.add(piece, at)
        numbers[end._pause] = index
    until(10**12)
    rest = end.flush()
    return inputs, rest.pieces if rest else ()


@pytest.mark.parametrize("seed", range(400))
def test_random_timelines_match_a_plain_simulation(seed):
    pick = random.Random(seed)
    at, timeline, script = 0, [], []
    for index in range(pick.randint(1, 30)):
        at += pick.choice([pick.randint(1, 299), pick.randint(300, 1500), pick.randint(1500, 5000)])
        timeline.append((at, "x" * pick.randint(1, 3) + str(index)))
        script.append([(pick.random() < 0.5, pick.choice([11, 157, 633, 5000])) for _ in range(2)])
    closed, rest = drive(timeline, script)
    assert (closed, rest) == expected(timeline, script)
    assert [p for _, pieces, _ in closed for p in pieces] + list(rest) == [p for _, p in timeline]


def test_the_baseline_and_the_arguments():
    usual = baseline.SilenceLimit(10)
    usual.add("a", 0)
    assert usual.poll(9) is None and usual.next_due() == 10
    assert usual.poll(10) == CompleteInput(("a",), "quiet")
    for options in (
        {"quiet": 0},
        {"again": 100},
        {"minimum": 4000},
        {"judge_limit": 2800},
        {"maximum": 0},
        {"failures": 0},
    ):
        with pytest.raises(ValueError):
            make(**options)
