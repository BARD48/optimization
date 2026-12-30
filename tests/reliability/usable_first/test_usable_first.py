import subprocess
import sys
import threading

import pytest

from velopt.reliability.usable_first import StagedItems, StageReport, run_stages
from velopt.reliability.usable_first.benchmark import SUITE


@pytest.fixture
def items():
    with StagedItems(max_attempts=2) as opened:
        yield opened


def test_an_item_is_whole_and_marked_from_the_first_moment_to_the_last(items):
    assert items.get("a") is None
    published = items.publish("a", {"text": "x"}, ["one", "two"])
    assert items.get("a") == published
    seen = []

    def one(item):
        seen.append(items.get("a"))  # what a reader gets while the enrichment is running
        return 1

    def two(item):
        seen.append(items.get("a"))
        return item.extras["one"] + 1

    assert run_stages(items, {"one": one, "two": two}) == StageReport(added=2)
    seen.append(items.get("a"))
    assert [item.value for item in seen] == [{"text": "x"}] * 3
    assert [item.waiting for item in seen] == [("one", "two"), ("two",), ()]
    assert [item.extras for item in seen] == [{}, {"one": 1}, {"one": 1, "two": 2}]
    assert [item.complete for item in seen] == [False, False, True]
    assert run_stages(items, {"one": one, "two": two}) == StageReport()  # nothing is left


def test_an_item_without_enrichments_is_complete_at_once(items):
    assert items.publish("a", None).complete
    assert items.get("a").complete and items.get("a").value is None


def test_a_failed_enrichment_takes_nothing_away_and_does_not_stop_the_others(items):
    items.publish("a", 1, ["bad", "good"])
    calls = []

    def bad(item):
        calls.append(item.key)
        raise ValueError(f"try {len(calls)}")

    stages = {"bad": bad, "good": lambda item: "g"}
    assert run_stages(items, stages) == StageReport(added=1, failed=1)
    item = items.get("a")
    assert (item.value, item.extras, item.waiting, item.failed) == (1, {"good": "g"}, ("bad",), {})
    assert run_stages(items, stages) == StageReport(failed=1)
    item = items.get("a")
    assert item.failed == {"bad": "ValueError: try 2"} and item.waiting == ()
    assert item.value == 1 and not item.complete
    assert run_stages(items, stages) == StageReport() and len(calls) == 2
    items.publish("a", 1, ["bad"])  # a new version starts afresh
    assert run_stages(items, {"bad": lambda item: "fine"}) == StageReport(added=1)
    assert items.get("a").complete


def test_a_result_for_an_older_version_is_dropped(items):
    items.publish("a", "old", ["length"])

    def length(item):
        if item.value == "old":
            items.publish("a", "newer", ["length"])  # replaced while the work is going on
        return len(item.value)

    # The new version is found by the same run.
    assert run_stages(items, {"length": length}) == StageReport(added=1, stale=1)
    assert items.get("a").extras == {"length": 5}


def test_an_error_about_an_older_version_does_not_mark_the_new_one(items):
    items.publish("a", "old", ["x"])

    def stage(item):
        items.publish("a", "new", ["x"])
        raise ValueError

    run_stages(items, {"x": stage}, limit=1)
    item = items.get("a")
    assert (item.value, item.waiting, item.failed) == ("new", ("x",), {})
    rows = items._db.execute("SELECT attempts, error FROM staged_extras").fetchall()
    assert rows == [(0, None)]


def test_a_removed_item_does_not_come_back_and_its_version_is_not_used_again(items):
    old = items.publish("a", 1, ["x"])
    assert items.remove("a") and not items.remove("a")
    assert not items.attach(old, "x", "late") and items.get("a") is None
    new = items.publish("a", 2, ["x"])
    assert new.version > old.version
    assert not items.attach(old, "x", "late") and items.get("a").extras == {}


def test_attaching_twice_changes_nothing(items):
    item = items.publish("a", 1, ["x"])
    assert items.attach(item, "x", "first") and not items.attach(item, "x", "second")
    assert items.get("a").extras == {"x": "first"}
    assert not items.attach(item, "unknown", 1)


def test_an_enrichment_without_a_function_keeps_waiting(items):
    items.publish("a", 1, ["here", "elsewhere"])
    assert run_stages(items, {}) == StageReport()
    assert run_stages(items, {"here": lambda item: 1}) == StageReport(added=1)
    assert items.get("a").waiting == ("elsewhere",)


def test_the_limit_ends_a_run_and_the_next_one_goes_on(items):
    for key in "abc":
        items.publish(key, key, ["x", "y"])
    order = []

    def stage(item):
        order.append(item.key)
        return 0

    stages = {"x": stage, "y": stage}
    assert run_stages(items, stages, limit=0) == StageReport()
    assert run_stages(items, stages, limit=3).added == 3
    assert run_stages(items, stages).added == 3
    assert order == list("aabbcc")


def test_what_json_cannot_hold_is_refused(items):
    with pytest.raises(TypeError):
        items.publish("a", object())
    assert items.get("a") is None
    items.publish("a", 1, ["x"])
    assert run_stages(items, {"x": lambda item: object()}) == StageReport(failed=1)
    assert items.get("a").waiting == ("x",)


def test_an_interrupted_run_is_continued_and_counts_as_an_attempt(tmp_path):
    path = tmp_path / "items.db"
    with StagedItems(path, max_attempts=2) as items:
        items.publish("a", 1, ["done", "deadly"])

    def deadly(item):
        raise KeyboardInterrupt

    for _ in range(2):
        with StagedItems(path, max_attempts=2) as items, pytest.raises(KeyboardInterrupt):
            run_stages(items, {"done": lambda item: 1, "deadly": deadly})
    with StagedItems(path, max_attempts=2) as items:
        assert items.get("a").extras == {"done": 1} and items.get("a").waiting == ("deadly",)
        assert run_stages(items, {"deadly": deadly}) == StageReport()  # not begun a third time
        assert items.get("a").failed == {"deadly": "interrupted"}


def test_a_killed_process_leaves_a_readable_item(tmp_path):
    path = tmp_path / "items.db"
    code = (
        "import os, sys\n"
        "from velopt.reliability.usable_first import StagedItems, run_stages\n"
        "items = StagedItems(sys.argv[1])\n"
        "items.publish('a', 'text', ['x', 'y'])\n"
        "run_stages(items, {'x': lambda item: 1, 'y': lambda item: os._exit(7)})\n"
    )
    done = subprocess.run([sys.executable, "-c", code, str(path)], timeout=30, check=False)
    assert done.returncode == 7
    with StagedItems(path) as items:
        item = items.get("a")
        assert (item.value, item.extras, item.waiting) == ("text", {"x": 1}, ("y",))
        assert run_stages(items, {"y": lambda item: 2}) == StageReport(added=1)
        assert items.get("a").complete


def test_two_workers_store_every_result_once(items):
    for number in range(20):
        items.publish(str(number), number, ["double"])
    barrier, reports, errors = threading.Barrier(2, timeout=5), [], []

    def work():
        try:
            barrier.wait()
            reports.append(run_stages(items, {"double": lambda item: item.value * 2}))
        except Exception as error:
            errors.append(error)

    threads = [threading.Thread(target=work, daemon=True) for _ in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(10)
        assert not thread.is_alive()
    assert errors == [] and sum(report.added for report in reports) == 20
    assert all(items.get(str(n)).extras == {"double": n * 2} for n in range(20))


def test_wrong_arguments_and_a_closed_store(tmp_path):
    with pytest.raises(ValueError, match="max_attempts"):
        StagedItems(max_attempts=0)
    with StagedItems(tmp_path / "items.db") as items:
        with pytest.raises(ValueError, match="differ"):
            items.publish("a", 1, ["x", "x"])
        assert items.get("a") is None
    with pytest.raises(Exception, match="closed"):
        items.get("a")


def test_the_benchmark_shows_items_readable_earlier():
    work = SUITE.datasets["small"]()
    expected, result = (variant.run(work) for variant in SUITE.variants)
    assert SUITE.equivalent(expected, result) and expected.steps == result.steps
    assert max(result.readable_after) == len(work.documents) < max(expected.readable_after)
