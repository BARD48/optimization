import asyncio
import subprocess
import sys
import threading

import pytest

from velopt.concurrency.inherited_priority import (
    DEFAULT_CLASS,
    WorkClass,
    baseline,
    carry,
    current_class,
    optimized,
    pack_class,
    unpack_class,
    work_class,
)


def test_outside_every_scope_it_is_the_default_as_in_the_baseline():
    assert current_class() is DEFAULT_CLASS is baseline.class_of_call()
    assert baseline.class_of_call(WorkClass.BULK) is WorkClass.BULK


def test_the_outer_scope_may_ask_for_anything():
    with work_class(WorkClass.URGENT) as got:
        assert got is WorkClass.URGENT


def test_nested_code_lowers_but_does_not_raise():
    with work_class(WorkClass.NORMAL):
        with work_class(WorkClass.BULK):
            assert current_class() is WorkClass.BULK
            with work_class(WorkClass.URGENT) as got:
                assert got is WorkClass.BULK
            with work_class(WorkClass.URGENT, override=True):
                assert current_class() is WorkClass.URGENT
            assert current_class() is WorkClass.BULK
        assert current_class() is WorkClass.NORMAL


def test_the_former_class_returns_after_an_exception():
    with pytest.raises(KeyError), work_class(WorkClass.BULK):
        raise KeyError
    assert current_class() is DEFAULT_CLASS


def test_an_unknown_class_is_refused():
    with pytest.raises(ValueError), work_class(7):
        pass


def test_packing_round_trip_and_damage():
    for member in WorkClass:
        assert unpack_class(pack_class(member)) is member
    with work_class(WorkClass.BULK):
        assert pack_class() == "wc1:bulk"
    for damaged in (None, "", "bulk", "wc1:", "wc1:BULK", "wc2:bulk", 3, b"wc1:bulk"):
        assert unpack_class(damaged) is DEFAULT_CLASS


def test_tasks_and_to_thread_inherit_it():
    async def main():
        async def child():
            return current_class()

        with work_class(WorkClass.BULK):
            task = asyncio.create_task(child())
            in_thread = await asyncio.to_thread(current_class)
        return await task, in_thread

    assert asyncio.run(main()) == (WorkClass.BULK, WorkClass.BULK)


def test_a_plain_thread_needs_carry():
    seen = []

    def note():
        seen.append(current_class())

    with work_class(WorkClass.URGENT):
        threads = [threading.Thread(target=note), threading.Thread(target=carry(note))]
    for thread in threads:
        thread.start()
        thread.join(5)
    assert seen == [DEFAULT_CLASS, WorkClass.URGENT]


def test_carry_restores_the_caller_also_after_an_error():
    def fail():
        raise OSError

    with work_class(WorkClass.BULK):
        bound = carry(fail)
    with pytest.raises(OSError):
        bound()
    assert current_class() is DEFAULT_CLASS


def test_it_crosses_a_process_border_as_text():
    script = (
        "import importlib.util, sys\n"
        "spec = importlib.util.spec_from_file_location('m', sys.argv[1])\n"
        "m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)\n"
        "print(m.unpack_class(sys.argv[2]).name)\n"
    )
    with work_class(WorkClass.URGENT):
        packed = pack_class()
    done = subprocess.run(
        [sys.executable, "-c", script, optimized.__file__, packed],
        capture_output=True,
        text=True,
        timeout=30,
        check=True,
    )
    assert done.stdout.strip() == "URGENT"
