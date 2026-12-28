import random
import threading

import pytest

from velopt.reliability.repeated_call_guard import Advice, RepeatGuard

HOURS = {"text": "opening hours", "page": 1}


def call(guard, name, arguments, answer="known", **how):
    """What the loop around the guard does. Returns (ran, answer, warning)."""
    advice = guard.before(name, arguments)
    if advice.run:
        assert advice == Advice(True)
        return True, answer, guard.after(name, arguments, answer, **how)
    return False, "withdrawn" if advice.withdrawn else advice.answer, advice.warning


def test_known_answer_then_warning_then_withdrawn():
    guard = RepeatGuard(warn_after=2, withdraw_after=4)
    assert call(guard, "search", HOURS) == (True, "known", None)
    assert call(guard, "search", HOURS) == (False, "known", None)
    for count in (2, 3):
        ran, answer, warning = call(guard, "search", HOURS)
        assert (ran, answer) == (False, "known")
        assert f"last {count} calls of 'search'" in warning and "withdrawn at 4" in warning
    assert guard.withdrawn == frozenset()
    ran, answer, warning = call(guard, "search", HOURS)
    assert (ran, answer) == (False, "withdrawn") and "no longer available" in warning
    assert guard.withdrawn == {"search"}
    assert call(guard, "search", {"text": "something else"})[1] == "withdrawn"
    assert call(guard, "open", HOURS) == (True, "known", None)


@pytest.mark.parametrize(
    ("one", "other"),
    [
        ({"page": 1}, {"page": 2}),
        ({"page": 1}, {"page": 1.5}),
        ({"page": 1}, {"page": "1"}),
        ({"page": 1}, {"page": True}),
        ({"page": 10**20}, {"page": 10**20 + 1}),
        ({"text": "room 12"}, {"text": "room 13"}),
        ({"text": "x\u00b2"}, {"text": "x2"}),
        ({"ids": [1, 23]}, {"ids": [12, 3]}),
        ({"ids": [1, 2]}, {"ids": [2, 1]}),
        ({"a": None}, {}),
        ({"a": {"1": 0}}, {"a": {1: 0}}),
        ({"a": '1","b":"2'}, {"a": "1", "b": "2"}),
    ],
)
def test_calls_that_differ_in_a_value_are_different(one, other):
    guard = RepeatGuard(warn_after=1, withdraw_after=1)
    assert call(guard, "search", one, "first") == (True, "first", None)
    assert call(guard, "search", other, "second") == (True, "second", None)
    assert guard.before("search", one).withdrawn


def test_the_order_of_the_arguments_does_not_matter():
    guard = RepeatGuard()
    call(guard, "search", {"a": {"x": 1, "y": [1, 2]}, "b": "2"})
    assert call(guard, "search", {"b": "2", "a": {"y": (1, 2), "x": 1}}) == (False, "known", None)
    assert guard.before("open", {"a": {"x": 1, "y": [1, 2]}, "b": "2"}).run


def test_a_similar_call_runs_but_counts_when_it_brings_nothing_new():
    guard = RepeatGuard(warn_after=1, withdraw_after=3)
    call(guard, "search", HOURS)
    ran, _, warning = call(guard, "search", {"text": " Opening\n HOURS", "page": 1})
    assert ran and "last 1 calls" in warning
    ran, _, warning = call(guard, "search", {"text": "OPENING hours", "page": 1})
    assert ran and "last 2 calls" in warning
    assert call(guard, "search", {"text": "Opening hours", "page": 1}, "new") == (True, "new", None)
    assert call(guard, "search", {"text": "opening hours", "page": 2}) == (True, "known", None)


def test_something_new_ends_the_count_of_its_own_option_only():
    guard = RepeatGuard(warn_after=2, withdraw_after=3)
    for name in ("search", "open"):
        call(guard, name, HOURS)
        call(guard, name, HOURS)
        assert call(guard, name, HOURS)[2]
    call(guard, "search", {"page": 9}, "new")
    assert call(guard, "search", HOURS) == (False, "known", None)
    assert call(guard, "open", HOURS)[1] == "withdrawn"
    assert guard.withdrawn == {"open"}


def test_failures_run_again_but_not_for_ever():
    guard = RepeatGuard(warn_after=2, withdraw_after=3)
    assert call(guard, "search", {"page": 1}, "no route", failed=True) == (True, "no route", None)
    ran, _, warning = call(guard, "search", {"page": 1}, "no route", failed=True)
    assert ran and "last 2 calls" in warning
    ran, _, warning = call(guard, "search", {"page": 2}, "no route", failed=True)
    assert ran and "no longer available" in warning and guard.withdrawn == {"search"}
    assert guard.before("search", {"page": 3}).withdrawn


def test_a_success_ends_a_row_of_failures():
    guard = RepeatGuard(warn_after=1, withdraw_after=2)
    assert call(guard, "search", HOURS, failed=True)[2]
    assert call(guard, "search", HOURS) == (True, "known", None)
    assert call(guard, "search", {"page": 2}, failed=True)[2]
    assert guard.withdrawn == frozenset()


def test_changing_calls_run_each_time():
    guard = RepeatGuard(changing=["status"], warn_after=1, withdraw_after=3)
    for _ in range(50):
        assert call(guard, "status", {"job": 7}, "running") == (True, "running", None)
    for _ in range(2):
        assert call(guard, "status", {"job": 7}, "no answer", failed=True)[2]
    assert call(guard, "status", {"job": 7}, "running") == (True, "running", None)
    for _ in range(3):
        call(guard, "status", {"job": 7}, "no answer", failed=True)
    assert guard.withdrawn == {"status"}


def test_after_a_change_the_known_answers_are_not_used():
    guard = RepeatGuard()
    call(guard, "read", {"file": "a"}, "old")
    guard.forget()
    assert call(guard, "read", {"file": "a"}, "new") == (True, "new", None)
    assert call(guard, "read", {"file": "a"}, "?") == (False, "new", None)


def test_answers_of_any_kind_are_known():
    guard = RepeatGuard(withdraw_after=9)
    for number, answer in enumerate((None, "", 0, [], {"a": 1})):
        assert call(guard, "search", {"n": number}, answer)[0]
        assert call(guard, "search", {"n": number}, "?")[:2] == (False, answer)


def test_two_runs_know_nothing_of_each_other():
    one, other = RepeatGuard(), RepeatGuard()
    call(one, "search", HOURS)
    assert call(other, "search", HOURS)[0]


def test_memory_is_bounded():
    guard = RepeatGuard(remember=10)
    for number in range(1000):
        call(guard, "search", {"n": number})
        call(guard, f"option {number}", {}, failed=True)
    assert len(guard._known) == len(guard._similar) == len(guard._fruitless) == 10
    assert not guard.before("search", {"n": 999}).run and guard.before("search", {"n": 1}).run


def test_a_used_answer_stays_longer():
    guard = RepeatGuard(remember=2, withdraw_after=9)
    call(guard, "search", {"n": 1})
    call(guard, "search", {"n": 2})
    assert not call(guard, "search", {"n": 1})[0]
    call(guard, "search", {"n": 3})
    assert not call(guard, "search", {"n": 1})[0]
    assert call(guard, "search", {"n": 2})[0]


def test_random_loops_never_get_a_wrong_answer():
    pick = random.Random(5)
    for _ in range(50):
        guard = RepeatGuard(warn_after=2, withdraw_after=1000, remember=pick.randint(1, 20))
        for _ in range(60):
            arguments = {"n": pick.randrange(8), "t": pick.choice(["a", "A", " a", "b"])}
            name = pick.choice(["search", "open"])
            right = f"{name} {arguments['n']} {arguments['t']}"
            assert call(guard, name, arguments, right)[1] == right


def test_threads_lose_no_count():
    guard = RepeatGuard(warn_after=1, withdraw_after=10**6)
    call(guard, "search", HOURS)
    start = threading.Barrier(8)

    def work():
        start.wait(10)
        for _ in range(200):
            guard.before("search", HOURS)

    threads = [threading.Thread(target=work) for _ in range(8)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(30)
        assert not thread.is_alive()
    assert "last 1601 calls" in guard.before("search", HOURS).warning


def test_wrong_arguments():
    for wrong in ({"warn_after": 0}, {"warn_after": 5}, {"remember": 0}):
        with pytest.raises(ValueError, match="warn_after"):
            RepeatGuard(**wrong)
    with pytest.raises(ValueError, match="changing"):
        RepeatGuard(changing="status")
    with pytest.raises(TypeError, match="not set"):
        RepeatGuard().before("search", {"ids": {1, 2}})
