import json
import random
import threading
from collections import Counter

import pytest

from velopt.measurement.marked_requests import (
    MarkedRun,
    find_marks,
    mark_changes_key,
    new_mark,
)
from velopt.measurement.marked_requests.baseline import totals_agree
from velopt.measurement.marked_requests.benchmark import optimized_report


def test_marks_are_unique_and_found_in_nested_data():
    marks = [new_mark() for _ in range(1000)]
    assert len(set(marks)) == 1000
    a, b, c, d = marks[:4]
    data = {"x": [f"say {a}.", (b.encode(),)], c: {"note": {d}}, "n": 7}
    assert find_marks(data) == {a, b, c, d}
    assert find_marks(json.dumps({"note": a})) == {a}
    assert find_marks("mk-123 and nothing else") == set()


def test_totals_agree_and_the_marks_name_the_requests():
    report = optimized_report(200, after_effect=True, early_answer=True)
    calls = sum(times * requests for times, requests in report.distribution["model"].items())
    assert totals_agree(report.told["accepted"], calls, calls)
    assert report.distribution["model"] == {0: 20, 1: 160, 2: 20}
    assert report.distribution["rows"] == report.distribution["model"]
    assert len(report.marks("lost")) == len(report.marks("doubled")) == 20
    assert not report.clean and report.told["accepted"] == 200


def test_the_service_without_faults_or_with_deduplication_is_clean():
    assert optimized_report(100).clean
    assert optimized_report(100, after_effect=True, deduplicate=True).clean


@pytest.mark.parametrize("seed", range(5))
def test_every_combination_of_answer_and_effect_matches_a_plain_count(seed):
    draw = random.Random(seed)
    run, truth = MarkedRun(), {}
    for _ in range(300):
        mark = run.mark()
        answer = draw.choice(["accepted", "refused", "unknown", None])
        calls, rows = draw.choice([0, 1, 1, 2]), draw.choice([0, 1, 1, 2])
        if answer:
            run.told(mark, answer)
        for _ in range(calls):
            run.downstream(f"<{mark}>", "model")
        run.stored([{"note": mark}] * rows)
        truth[mark] = (answer or "unknown", calls, rows)
    report = run.report(calls={"model": 1})
    wanted = Counter()
    for mark, (answer, calls, rows) in truth.items():
        done = calls or rows
        if answer == "accepted" and (calls < 1 or rows < 1):
            wanted["lost", mark] = 1
        if calls > 1 or rows > 1:
            wanted["doubled", mark] = 1
        if answer == "refused" and done:
            wanted["done although refused", mark] = 1
        if answer == "unknown" and done:
            wanted["unknown and done", mark] = 1
    assert Counter((v, d.mark) for d in report.deviations for v in d.verdicts) == wanted
    assert report.distribution["model"] == dict(
        sorted(Counter(calls for _, calls, _ in truth.values()).items())
    )
    assert report.unanswered > 0 and report.sent == 300


def test_strangers_unmarked_calls_batches_and_undeclared_kinds():
    run = MarkedRun()
    one, two, stranger = run.mark(), run.mark(), new_mark()
    for mark in (one, two):
        run.told(mark, "accepted")
    run.downstream([one, two], "embed")
    run.downstream("no mark here", "embed")
    run.downstream(stranger, "embed")
    run.downstream(one, "rerank")
    report = run.report(calls={"embed": 1}, rows=None)
    assert report.strangers == {"embed": (stranger,)} and report.unmarked == {"embed": 1}
    assert report.marks("unexpected call") == (one,) and not report.marks("lost")
    assert not report.clean


def test_a_mark_that_does_not_travel_is_visible():
    run = MarkedRun()
    mark = run.mark()
    run.told(mark, "accepted")
    run.downstream(mark.encode().hex(), "model")
    report = run.report(calls={"model": 1}, rows=None)
    assert report.unmarked == {"model": 1} and report.marks("lost") == (mark,)


def test_the_place_of_the_mark_is_tested_against_the_cache_key():
    assert mark_changes_key(lambda mark: ("question " + mark, "model"))
    assert not mark_changes_key(lambda mark: ("question", "model"))


def test_wrong_use_is_refused():
    run = MarkedRun()
    mark = run.mark()
    run.told(mark, "accepted")
    run.told(mark, "accepted")
    for bad in (lambda: run.told(mark, "refused"), lambda: run.told(new_mark(), "accepted")):
        with pytest.raises(ValueError):
            bad()
    with pytest.raises(ValueError):
        run.told(mark, "yes")
    with pytest.raises(ValueError):
        run.downstream(mark, "rows")
    with pytest.raises(ValueError):
        run.report(rows=None)


def test_no_count_is_lost_between_threads():
    run = MarkedRun()
    marks = [run.mark() for _ in range(100)]
    threads = [
        threading.Thread(target=lambda: [run.downstream(mark, "model") for mark in marks])
        for _ in range(8)
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(10)
    assert run.report(calls={"model": 8}, rows=None).distribution["model"] == {8: 100}
