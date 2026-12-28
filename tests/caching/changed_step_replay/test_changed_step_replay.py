import random
import threading

import pytest

from velopt.caching.changed_step_replay import Step, StepRunner
from velopt.caching.changed_step_replay.baseline import RunAll


def joined(name):
    """A step function whose output shows its name and all its inputs."""
    return lambda *values: f"{name}({','.join(map(str, values))})"


def chain(version="1"):
    return [
        Step("a", joined("a"), ("x",)),
        Step("b", joined("b" + version), ("a",), version),
        Step("c", joined("c"), ("b", "y")),
        Step("side", joined("side"), ("a",)),
    ]


def test_only_what_a_change_reaches_runs_again():
    runner = StepRunner()
    outputs, executed = runner.run(chain(), {"x": 1, "y": 2})
    assert outputs == {"a": "a(1)", "b": "b1(a(1))", "c": "c(b1(a(1)),2)", "side": "side(a(1))"}
    assert sorted(executed) == ["a", "b", "c", "side"]
    assert runner.run(chain(), {"x": 1, "y": 2}) == (outputs, ())
    assert runner.run(chain(), {"x": 1, "y": 3}).executed == ("c",)
    changed = runner.run(chain("2"), {"x": 1, "y": 2})
    assert changed.executed == ("b", "c") and changed.outputs["c"] == "c(b2(a(1)),2)"
    assert sorted(runner.run(chain(), {"x": 9, "y": 2}).executed) == ["a", "b", "c", "side"]
    assert runner.run(chain(), {"x": 1, "y": 2}) == (outputs, ())  # still known


def test_steps_after_an_unchanged_output_do_not_run():
    steps = [Step("size", len, ("text",)), Step("line", joined("line"), ("size",))]
    runner = StepRunner()
    runner.run(steps, {"text": "abc"})
    assert runner.run(steps, {"text": "xyz"}) == ({"size": 3, "line": "line(3)"}, ("size",))


def random_pipeline(pick, size):
    """Each step needs some of the inputs and of the steps before it."""
    names, steps = ["i0", "i1", "i2"], []
    for number in range(size):
        needs = tuple(pick.choices(names, k=pick.randrange(4)))
        steps.append(Step(f"s{number}", None, needs, version=0))
        names.append(f"s{number}")
    return steps


def with_functions(steps):
    """The function belongs to the version. The modulus makes equal outputs likely."""

    def function(name, version):
        weight = int(name[1:]) * 7 + version * 3
        return lambda *values: (weight + sum(3**i * v for i, v in enumerate(values))) % 5

    return [Step(s.name, function(s.name, s.version), s.needs, str(s.version)) for s in steps]


def test_random_pipelines_and_changes_against_full_runs():
    pick = random.Random(10)
    executed = given = 0
    for _ in range(30):
        steps, runner = random_pipeline(pick, 8), StepRunner(max_outputs=40)
        inputs = {f"i{number}": number for number in range(3)}
        for _ in range(20):
            if pick.random() < 0.5:
                inputs[f"i{pick.randrange(3)}"] = pick.randrange(5)
            else:
                place = pick.randrange(8)
                old = steps[place]
                steps[place] = Step(old.name, None, old.needs, pick.randrange(3))
            ready = with_functions(steps)
            expected = RunAll().run(ready, inputs)
            shuffled = pick.sample(ready, len(ready))
            result = runner.run(shuffled, inputs)
            assert result.outputs == expected.outputs
            executed += len(result.executed)
            given += len(ready)
    assert executed < given / 2


def test_after_a_failure_the_next_run_continues():
    ran, broken = [], [True]

    def step(name):
        def run(*values):
            ran.append(name)
            if name == "b" and broken[0]:
                raise OSError("disk full")
            return name

        return run

    steps = [
        Step("a", step("a")),
        Step("b", step("b"), ("a",)),
        Step("c", step("c"), ("b",)),
    ]
    runner = StepRunner()
    for _ in range(2):
        with pytest.raises(OSError, match="disk full") as caught:
            runner.run(steps, {})
        assert caught.value.__notes__ == ["in step 'b'"]
    broken[0] = False
    assert runner.run(steps, {}).executed == ("b", "c")
    assert ran == ["a", "b", "b", "b", "c"]


def test_inputs_that_look_alike_are_different():
    steps, runner = [Step("s", repr, ("x",))], StepRunner()
    values = [1, 1.0, True, "1", b"1", None, "None", [1], (1,), [[1]], {}, [], {"a": 1}, {1: 1}]
    for value in values:
        assert runner.run(steps, {"x": value}) == ({"s": repr(value)}, ("s",))


def test_neighbouring_inputs_do_not_run_into_each_other():
    steps, runner = [Step("s", joined("s"), ("x", "y"))], StepRunner(digest=str.encode)
    for x, y in (("ab", "c"), ("a", "bc"), ("", "abc"), ("abc", "")):
        assert runner.run(steps, {"x": x, "y": y}).executed == ("s",)


def test_two_steps_do_not_take_each_others_outputs():
    steps = [Step("a", joined("a"), ("x",)), Step("b", joined("b"), ("x",))]
    assert StepRunner().run(steps, {"x": 1}).outputs == {"a": "a(1)", "b": "b(1)"}
    # ("a", "b1") and ("ab", "1") would be the same when simply joined
    runner = StepRunner()
    runner.run([Step("a", lambda: "first", version="b1")], {})
    assert runner.run([Step("ab", lambda: "second")], {}).outputs == {"ab": "second"}


def test_only_needed_outputs_must_have_a_digest():
    runner, thing = StepRunner(), object()
    last = [Step("last", lambda: thing)]
    assert runner.run(last, {}).outputs["last"] is runner.run(last, {}).outputs["last"] is thing
    with pytest.raises(TypeError, match="no digest of a object"):
        runner.run([*last, Step("more", repr, ("last",))], {})
    named = StepRunner(digest=lambda value: repr(value).encode())
    assert named.run([*last, Step("more", repr, ("last",))], {}).outputs["more"] == repr(thing)


def test_none_and_an_empty_pipeline():
    runner, calls = StepRunner(), []
    steps = [Step("nothing", lambda: calls.append(1))]
    for _ in range(2):
        assert runner.run(steps, {}).outputs == {"nothing": None}
    assert calls == [1]
    assert runner.run([], {"x": 1}) == ({}, ())


@pytest.mark.parametrize(
    ("steps", "reason"),
    [
        ([Step("a", len), Step("a", len)], "'a' is used twice"),
        ([Step("x", len)], "'x' is used twice"),
        ([Step("a", len, ("b",))], "needs 'b', which nobody provides"),
        ([Step("a", len, ("b",)), Step("b", len, ("a",))], "cycle"),
        ([Step("a", len, ("a",))], "cycle"),
    ],
)
def test_a_pipeline_that_cannot_run_is_refused_before_it_starts(steps, reason):
    ran = []
    with pytest.raises(ValueError, match=reason):
        StepRunner().run([Step("first", lambda: ran.append(1)), *steps], {"x": 1})
    assert ran == []


def test_the_number_of_outputs_is_bounded_and_a_run_still_complete():
    runner = StepRunner(max_outputs=1)
    expected = RunAll().run(chain(), {"x": 1, "y": 2}).outputs
    for _ in range(2):
        assert runner.run(chain(), {"x": 1, "y": 2}).outputs == expected
    assert len(runner._kept) == 1
    with pytest.raises(ValueError, match="max_outputs"):
        StepRunner(max_outputs=0)


def test_threads_share_a_runner():
    runner, start, wrong = StepRunner(max_outputs=20), threading.Barrier(5), []

    def work(seed):
        pick = random.Random(seed)
        start.wait(5)
        for _ in range(150):
            inputs = {"x": pick.randrange(4), "y": pick.randrange(4)}
            if runner.run(chain(), inputs).outputs != RunAll().run(chain(), inputs).outputs:
                wrong.append(inputs)

    threads = [threading.Thread(target=work, args=(seed,), daemon=True) for seed in range(5)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(10)
    assert not any(thread.is_alive() for thread in threads)
    assert wrong == []
