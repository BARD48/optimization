import pytest

from velopt.concurrency.escalate_in_place import Escalator, StepReport, baseline


def script(*reports):
    """A step that gives the reports in order and notes what it was given."""
    calls, plan = [], list(reports)

    def step(option, state):
        calls.append((option, state))
        state.append(option)
        return plan.pop(0)

    return calls, step


FAIL, OK, DONE = StepReport(failed=True), StepReport(), StepReport(done=True)


def test_failures_in_a_row_switch_and_progress_resets_the_count():
    _, step = script(FAIL, FAIL, OK, FAIL, FAIL, FAIL, DONE)
    result = Escalator("ab", after=3).run(step, [])
    assert result.used == ("a",) * 6 + ("b",)
    assert result.done and len(result.state) == 7


def test_repeated_marks_count_as_no_progress():
    _, step = script(*[StepReport(mark=m) for m in "xyxy"], DONE)
    result = Escalator("ab", after=2).run(step, [])
    assert result.used == ("a", "a", "a", "a", "b")


def test_the_stronger_option_gets_a_copy_that_was_checked():
    calls, step = script(FAIL, DONE)
    checked = []

    def check(state):
        checked.append(state)
        return True

    start = []
    result = Escalator("ab", after=1, check=check).run(step, start)
    assert calls[1][1] is not calls[0][1]
    assert checked[0] is calls[1][1] is result.state
    assert start == ["a"]


def test_a_refused_copy_ends_the_run_with_the_old_state():
    _, step = script(FAIL)
    start = []
    result = Escalator("ab", after=1, check=lambda state: False).run(step, start)
    assert (result.reason, result.state, result.done) == ("state rejected", start, False)


def test_nothing_stronger_and_the_step_limit():
    _, step = script(FAIL, FAIL, FAIL)
    result = Escalator("ab", after=1).run(step, [])
    assert result.reason == "nothing stronger" and result.used == ("a", "b")
    _, step = script(OK, OK, OK)
    assert Escalator("ab").run(step, [], max_steps=2).reason == "step limit"
    assert Escalator("ab").run(step, [], max_steps=0).used == ()


def test_errors_are_raised():
    def broken(option, state):
        raise OSError("x")

    with pytest.raises(OSError):
        Escalator("ab").run(broken, [])


def test_it_solves_what_restarting_solves_with_fewer_steps():
    def step(option, state):
        if len(state) == 3 and option == "a":
            return FAIL
        state.append(len(state))
        return StepReport(done=len(state) == 5)

    usual = baseline.restart_stronger("ab", step, list, after=2)
    ours = Escalator("ab", after=2).run(step, [])
    assert usual.state == ours.state == [0, 1, 2, 3, 4]
    assert len(ours.used) == 7 < len(usual.used) == 10


def test_the_baseline_ends_the_same_ways():
    _, step = script(FAIL, FAIL)
    assert baseline.restart_stronger("ab", step, list, after=1).reason == "nothing stronger"
    _, step = script(OK, OK)
    assert baseline.restart_stronger("ab", step, list, max_steps=2).reason == "step limit"


@pytest.mark.parametrize(("options", "extra"), [("", {}), ("a", {"after": 0})])
def test_wrong_arguments(options, extra):
    with pytest.raises(ValueError):
        Escalator(options, **extra)
    with pytest.raises(ValueError):
        Escalator("a").run(lambda o, s: DONE, [], max_steps=-1)
