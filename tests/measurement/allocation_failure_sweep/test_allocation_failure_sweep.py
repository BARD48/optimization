import asyncio
import gc
import weakref

import pytest

from velopt.measurement.allocation_failure_sweep import (
    FailingStep,
    SweepIncomplete,
    baseline,
    sweep_failures,
)
from velopt.measurement.allocation_failure_sweep.benchmark import BUILDERS, HANDLES


class Documented(Exception):
    pass


@pytest.fixture(autouse=True)
def no_handles():
    HANDLES.open = 0
    yield
    HANDLES.open = 0


def sweep(name, count=4):
    build = BUILDERS[name]
    return sweep_failures(lambda step: build(count, step), gauge=lambda: HANDLES.open)


def test_a_sound_function_survives_every_step():
    report = sweep("sound")
    assert report.value == ([0, 1, 4, 9], 14)
    assert [outcome.step for outcome in report.outcomes] == [1, 2, 3, 4, 5, 6]
    assert {outcome.ended for outcome in report.outcomes} == {"fallback"}
    assert report.problems == ()


def test_a_guard_around_the_computation_alone_is_found_out():
    assert sweep("computation_guarded").problems == (
        "step 5: error escaped (MemoryError)",
        "step 6: error escaped (MemoryError)",
    )


def test_a_leak_is_found_even_when_the_result_is_right():
    report = sweep("leaks_late")
    assert [outcome.leaked for outcome in report.outcomes] == [0, 0, 0, 0, 1, 1]
    assert report.problems[0].startswith("step 5: 1 leaked (returned ([0, 1, 4, 9], 14)")


def test_half_a_result_is_found_out():
    report = sweep("keeps_half")
    assert [outcome.ended for outcome in report.outcomes[4:]] == ["wrong result"] * 2


def test_the_usual_two_tests_find_none_of_them():
    for build in BUILDERS.values():
        assert baseline.two_tests(lambda step, build=build: build(4, step)) == []


@pytest.mark.parametrize("weak", range(1, 8))
def test_the_one_weak_step_is_named(weak):
    def function(step):
        for number in range(1, 8):
            try:
                step()
            except MemoryError:
                if number == weak:
                    raise
        return "done"

    assert sweep_failures(function).problems == (f"step {weak}: error escaped (MemoryError)",)


def test_only_declared_errors_are_clean():
    def function(step):
        try:
            step()
        except OSError as error:
            raise Documented("no space") from error
        return step(str, 7)

    def full():
        return OSError("disk full")

    report = sweep_failures(function, error=full, clean=(Documented,))
    assert [outcome.ended for outcome in report.outcomes] == ["clean error", "error escaped"]
    assert report.outcomes[0].detail == "Documented: no space"
    assert report.problems == ("step 2: error escaped (OSError: disk full)",)
    assert not sweep_failures(function, error=full, clean=(Documented, OSError)).problems


def test_another_error_after_a_failure_is_a_problem():
    def function(step):
        try:
            value = step(int, 7)
        finally:
            print(value)
        return value

    (problem,) = sweep_failures(function).problems
    assert "UnboundLocalError" in problem


def test_an_injected_interrupt_is_judged_and_a_real_one_ends_the_sweep():
    def cancelled(step):
        step()
        return 1

    report = sweep_failures(cancelled, error=asyncio.CancelledError)
    assert report.outcomes[0].ended == "error escaped"

    def interrupted(step):
        try:
            step()
        except MemoryError:
            raise KeyboardInterrupt from None

    with pytest.raises(KeyboardInterrupt):
        sweep_failures(interrupted)


def test_accept_takes_another_result_of_the_fallback():
    def function(step):
        try:
            return step(list, "abc")
        except MemoryError:
            return "abc"

    assert sweep_failures(function).problems == ("step 1: wrong result (returned 'abc')",)
    assert not sweep_failures(function, accept=lambda r: list(r) == ["a", "b", "c"]).problems


def test_a_fallback_may_use_the_hook_and_retries_end():
    def function(step):
        while True:
            try:
                return step(sum, step(list, range(5)))
            except MemoryError:
                continue

    report = sweep_failures(function)
    assert report.value == 10 and len(report.outcomes) == 2 and not report.problems


def test_steps_that_appear_only_after_a_failure_are_swept_too():
    def function(step):
        try:
            step()
        except MemoryError:
            step()
            step()
        return "done"

    # The fault is over when the fallback begins, so only the first step can meet it.
    assert len(sweep_failures(function).outcomes) == 1


def test_what_waits_in_a_cycle_is_no_leak_and_a_kept_reference_is():
    alive = weakref.WeakSet()
    kept = []

    class Block:
        def __init__(self):
            alive.add(self)
            self.me = self

    def function(step, keep):
        block = Block()
        if keep:
            kept.append(block)
        try:
            step()
        finally:
            del block
        if keep:
            kept.pop()
        return 1

    def gauge():
        return len(alive)

    gc.collect()
    clean = sweep_failures(lambda step: function(step, False), clean=(MemoryError,), gauge=gauge)
    assert not clean.problems
    leaky = sweep_failures(lambda step: function(step, True), clean=(MemoryError,), gauge=gauge)
    assert leaky.problems == ("step 1: 1 leaked (MemoryError)",)


def test_real_files_that_the_result_holds_are_released(tmp_path):
    path, files = tmp_path / "data", []

    def open_file():
        files.append(open(path, "w"))  # noqa: SIM115 - closing it is what is tested
        return files[-1]

    def function(step, careful):
        file = step(open_file)
        try:
            step(file.write, "x")
        except MemoryError:
            if careful:
                file.close()
            raise
        return file

    def sweep_files(careful):
        return sweep_failures(
            lambda step: function(step, careful),
            clean=(MemoryError,),
            accept=lambda file: not file.closed,
            gauge=lambda: sum(not file.closed for file in files),
            release=lambda file: file.close(),
        )

    assert not sweep_files(careful=True).problems
    assert sweep_files(careful=False).problems == ("step 2: 1 leaked (MemoryError)",)
    for file in files:
        file.close()


def test_a_function_without_a_use_of_the_hook_proves_nothing():
    with pytest.raises(ValueError, match="made no step"):
        sweep_failures(lambda step: 1)


def test_a_function_that_fails_by_itself_shows_its_own_error():
    def broken(step):
        step()
        raise KeyError("own")

    with pytest.raises(KeyError, match="own"):
        sweep_failures(broken)


def test_a_leak_without_a_fault_is_an_error_of_its_own():
    used = [0]

    def function(step):
        step()
        used[0] += 1
        return 1

    with pytest.raises(ValueError, match="leaks without any fault"):
        sweep_failures(function, clean=(MemoryError,), gauge=lambda: used[0])


def test_a_result_that_is_never_accepted_is_an_error():
    with pytest.raises(ValueError, match="not accepted: nan"):
        sweep_failures(lambda step: step(float, "nan"))


def test_the_number_of_runs_is_limited():
    def endless(step):
        for _ in range(50):
            step()

    assert len(sweep_failures(endless, clean=(MemoryError,), max_steps=51).outcomes) == 50
    with pytest.raises(SweepIncomplete, match="more than 50"):
        sweep_failures(endless, clean=(MemoryError,), max_steps=50)
    with pytest.raises(ValueError, match="max_steps"):
        sweep_failures(endless, max_steps=0)


def test_coroutines_are_swept_with_a_loop_for_each_run():
    async def work(step):
        await asyncio.sleep(0)
        try:
            return step(int, "7")
        except MemoryError:
            return 7

    assert not sweep_failures(lambda step: asyncio.run(work(step))).problems


def test_the_hook_passes_arguments_and_results():
    step = FailingStep(2, MemoryError)
    assert step(dict, a=1) == {"a": 1}
    with pytest.raises(MemoryError):
        step(dict)
    assert step() is None and step.calls == 3
