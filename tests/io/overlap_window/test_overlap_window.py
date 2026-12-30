import json
import random
import threading

import pytest

from velopt.io.overlap_window import OverlapCursor
from velopt.io.overlap_window.benchmark import SUITE, make_feed


def run(cursor, rows, now=None):
    """One window over the rows the source shows; returns the ids that were handled."""
    handled = []
    with cursor.window(now) as window:
        for key, time in rows:
            if window.claim(key, time):
                handled.append(key)
                window.done(key, time)
    return handled


def test_a_row_that_commits_out_of_order_is_found_once():
    cursor = OverlapCursor(5)
    assert run(cursor, [("a", 10), ("b", 12)]) == ["a", "b"]
    assert (cursor.position, cursor.since) == (12, 7)
    assert run(cursor, [("a", 10), ("c", 11), ("b", 12)]) == ["c"]
    assert run(cursor, [("a", 10), ("c", 11), ("b", 12)]) == []


def test_the_overlap_reaches_exactly_as_far_as_it_says():
    cursor = OverlapCursor(5)
    run(cursor, [("a", 100)])
    assert run(cursor, [("edge", 95), ("late", 94.999)]) == ["edge"]
    assert cursor.too_late == 1


@pytest.mark.parametrize("seed", range(5))
def test_nothing_is_lost_or_repeated_under_random_delays_failures_and_restarts(seed):
    pick = random.Random(seed)
    overlap = 10.0
    rows = [(number, float(pick.randrange(200))) for number in range(400)]
    # A row shows up at most ``overlap`` after its time; polls are at 0, 3, 6...
    seen_at = {row: row[1] + pick.uniform(0, overlap) for row in rows}
    cursor = OverlapCursor(overlap)
    handled = []
    for now in range(0, 230, 3):
        since = cursor.since
        visible = [r for r in rows if seen_at[r] <= now and (since is None or r[1] >= since)]
        pick.shuffle(visible)
        fail_at = pick.randrange(1, 12) if pick.random() < 0.4 else None
        try:
            with cursor.window() as window:
                for number, (key, time) in enumerate(visible):
                    if window.claim(key, time):
                        if number == fail_at:
                            raise ConnectionError("the source went away")
                        handled.append(key)
                        window.done(key, time)
        except ConnectionError:
            assert cursor.since == since
        if pick.random() < 0.3:
            cursor = OverlapCursor(overlap, state=json.loads(json.dumps(cursor.state())))
    run_out = run(cursor, [r for r in rows if r[1] >= cursor.since])
    assert sorted(handled + run_out) == list(range(400))
    assert cursor.too_late == 0


def test_the_position_stays_when_the_window_fails_and_done_items_are_not_repeated():
    cursor = OverlapCursor(5)
    run(cursor, [("a", 10)])
    with pytest.raises(OSError, match="gone"), cursor.window() as window:
        assert window.claim("b", 50)
        window.done("b", 50)
        assert window.claim("c", 60)
        raise OSError("gone")
    assert (cursor.position, cursor.since) == (10, 5)
    assert run(cursor, [("a", 10), ("b", 50), ("c", 60)]) == ["c"]
    assert cursor.position == 60


def test_the_position_stays_while_a_claimed_item_is_not_done():
    cursor = OverlapCursor(0)
    with cursor.window() as window:
        for key, time in [("a", 1), ("bad", 2), ("c", 3)]:
            assert window.claim(key, time)
            if key != "bad":
                window.done(key, time)
        assert window.unfinished == 1
    assert cursor.position is None
    assert run(cursor, [("a", 1), ("bad", 2), ("c", 3)]) == ["bad"]
    assert cursor.position == 3


def test_only_ids_older_than_the_overlap_are_forgotten():
    cursor = OverlapCursor(10)
    run(cursor, [(n, n) for n in range(100)])
    assert cursor.since == 89 and len(cursor) == 11
    assert run(cursor, [(n, n) for n in range(89, 100)]) == []
    run(cursor, [(n, n) for n in range(100, 1000)])
    assert len(cursor) == 11


def test_an_empty_window_moves_nothing():
    cursor = OverlapCursor(5)
    assert run(cursor, []) == [] and cursor.since is None
    run(cursor, [("a", 10)])
    assert run(cursor, []) == [] and cursor.since == 5


def test_a_later_time_of_the_same_id_is_a_new_change_and_an_earlier_one_is_not():
    cursor = OverlapCursor(100)
    assert run(cursor, [("a", 10), ("a", 10), ("a", 12), ("a", 11)]) == ["a", "a"]
    assert run(cursor, [("a", 12), ("a", 15)]) == ["a"]


def test_an_item_on_two_pages_is_claimed_once_even_before_it_is_done():
    with OverlapCursor(5).window() as window:
        assert window.claim("a", 1) and not window.claim("a", 1)
        window.done("a", 1)
        assert not window.claim("a", 1)


def test_an_item_from_the_future_does_not_drag_the_position_along():
    cursor = OverlapCursor(5)
    assert run(cursor, [("a", 10), ("wrong", 9999)], now=11) == ["a", "wrong"]
    assert cursor.position == 11
    assert run(cursor, [("b", 12), ("wrong", 9999)], now=13) == ["b"]


def test_start_skips_what_lies_before_it():
    cursor = OverlapCursor(5, start=100)
    assert cursor.since == 100
    assert run(cursor, [("old", 99), ("new", 100)]) == ["new"]


def test_a_longer_overlap_after_a_restart_does_not_repeat_what_was_forgotten():
    cursor = OverlapCursor(2)
    run(cursor, [(n, n) for n in range(50)])
    longer = OverlapCursor(30, state=cursor.state())
    assert longer.since == cursor.since == 47
    assert run(longer, [(n, n) for n in range(60)]) == list(range(50, 60))
    assert longer.since == 47  # until the position has moved on far enough


def test_threads_share_one_window():
    cursor = OverlapCursor(1000)
    handled, lock = [], threading.Lock()
    barrier = threading.Barrier(4)

    with cursor.window() as window:

        def work():
            barrier.wait(5)
            for number in range(200):
                if window.claim(number, number):
                    with lock:
                        handled.append(number)
                    window.done(number, number)

        threads = [threading.Thread(target=work) for _ in range(4)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(10)
            assert not thread.is_alive()
    assert sorted(handled) == list(range(200)) and cursor.position == 199


def test_misuse_is_refused():
    cursor = OverlapCursor(5)
    with cursor.window() as window:
        with pytest.raises(RuntimeError, match="still open"), cursor.window():
            pass
        with pytest.raises(ValueError, match="not claimed"):
            window.done("a", 1)
        with pytest.raises(ValueError, match="finite"):
            window.claim("a", float("nan"))
    with pytest.raises(RuntimeError, match="over"):
        window.claim("a", 1)
    with cursor.window():  # the refused one did not leave the cursor locked
        pass


@pytest.mark.parametrize("overlap", [-1, float("nan"), float("inf")])
def test_a_wrong_overlap_is_refused(overlap):
    with pytest.raises(ValueError, match="overlap"):
        OverlapCursor(overlap)


@pytest.mark.parametrize("state", [{}, {"position": 1, "since": 0, "handled": [1], "too_late": 0}])
def test_a_wrong_state_is_refused(state):
    with pytest.raises(ValueError, match="state"):
        OverlapCursor(5, state=state)
    with pytest.raises(ValueError, match="not both"):
        OverlapCursor(5, start=1, state=state)


def test_the_usual_way_misses_rows_and_the_overlap_does_not():
    feed = make_feed(20, 20)
    usual, everything, overlap = (variant.run(feed) for variant in SUITE.variants)
    assert len(usual.handled) < feed.rows
    assert set(overlap.handled) == set(everything.handled) and len(overlap.handled) == feed.rows
    assert overlap.rows_read < everything.rows_read and overlap.ids_kept < everything.ids_kept
