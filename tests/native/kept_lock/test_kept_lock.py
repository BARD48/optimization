import ctypes
import errno
import itertools
import random
import sys
import threading
import time

import pytest

from velopt.native.kept_lock import baseline, keep_lock
from velopt.native.kept_lock.benchmark import sleeper
from velopt.native.kept_lock.example import C_LIBRARY

INT, TEXT = ctypes.c_int, ctypes.c_char_p
SIGNATURES = {
    "abs": ([INT], INT),
    "toupper": ([INT], INT),
    "strlen": ([TEXT], ctypes.c_size_t),
    "strtol": ([TEXT, ctypes.c_void_p, INT], ctypes.c_long),
}
_PYTHONAPI = 0x4
HAS_LOCK = getattr(sys, "_is_gil_enabled", lambda: True)()


def c_library(**options):
    return ctypes.CDLL(C_LIBRARY, **options)


def test_results_are_identical():
    library = c_library()
    held, usual = keep_lock(library, SIGNATURES), baseline.bind(library, SIGNATURES)
    assert held.keys() == usual.keys() == SIGNATURES.keys()
    draw = random.Random(4)
    for _ in range(300):
        number = draw.randrange(-(2**31) + 1, 2**31)
        text = bytes(draw.choices(range(1, 128), k=draw.randrange(20)))
        digits = str(draw.randrange(-(10**6), 10**6)).encode()
        for name, arguments in (
            ("abs", (number,)),
            ("toupper", (draw.randrange(128),)),
            ("strlen", (text,)),
            ("strtol", (digits, None, 10)),
        ):
            assert held[name](*arguments) == usual[name](*arguments)


def test_only_the_new_functions_keep_the_lock():
    library = c_library()
    before = library.abs
    before.argtypes, before.restype = [INT], INT
    held = keep_lock(library, {"abs": ([INT], INT)})["abs"]
    assert held is not before and held._flags_ & _PYTHONAPI
    assert not before._flags_ & _PYTHONAPI and not library["abs"]._flags_ & _PYTHONAPI
    assert library.abs is before and before(-2) == held(-2) == 2


@pytest.mark.parametrize("use_errno", [False, True])
def test_errno_is_handled_as_in_the_original_binding(use_errno):
    library = c_library(use_errno=use_errno)
    too_big = (b"9" * 40, None, 10)
    seen = []
    for functions in (baseline.bind(library, SIGNATURES), keep_lock(library, SIGNATURES)):
        ctypes.set_errno(0)
        functions["strtol"](*too_big)
        seen.append(ctypes.get_errno())
    assert seen == ([errno.ERANGE] * 2 if use_errno else [0, 0])


def test_argument_types_are_enforced():
    held = keep_lock(c_library(), SIGNATURES)
    for call in (lambda: held["abs"]("1"), lambda: held["strlen"](5), lambda: held["abs"](1.5)):
        with pytest.raises(ctypes.ArgumentError):
            call()
    with pytest.raises(TypeError):
        held["abs"]()


def test_a_pending_python_exception_is_raised():
    held = keep_lock(ctypes.pythonapi, {"PyLong_AsLong": ([ctypes.py_object], ctypes.c_long)})
    assert held["PyLong_AsLong"](41) == 41
    with pytest.raises(TypeError):
        held["PyLong_AsLong"]("not a number")


def test_callbacks_and_unknown_names_are_refused():
    library = c_library()
    compare = ctypes.CFUNCTYPE(INT, ctypes.c_void_p, ctypes.c_void_p)
    size = ctypes.c_size_t
    with pytest.raises(ValueError, match="qsort takes a callback"):
        keep_lock(library, {"qsort": ([ctypes.c_void_p, size, size, compare], None)})
    with pytest.raises(AttributeError):
        keep_lock(library, {"no_such_function_here": ([], None)})
    assert keep_lock(library, {}) == {}


def _ticks_around_a_sleep(bind):
    """When another thread ran, around one call that sleeps for 0.2 seconds."""
    sleep = sleeper(bind, 0.2)
    ticks, ended, running = [], threading.Event(), threading.Event()

    def count():
        while not ended.is_set() and len(ticks) < 100_000:
            ticks.append(time.perf_counter())
            running.set()
            time.sleep(0.001)

    thread = threading.Thread(target=count, daemon=True)
    thread.start()
    try:
        assert running.wait(10)
        time.sleep(0.01)
        start = time.perf_counter()
        sleep()
        end = time.perf_counter()
        time.sleep(0.01)
    finally:
        ended.set()
        thread.join(10)
    return ticks, start, end


@pytest.mark.skipif(not HAS_LOCK, reason="a free-threaded build has no lock to keep")
def test_a_blocking_call_that_keeps_the_lock_starves_other_threads():
    ticks, _, _ = _ticks_around_a_sleep(keep_lock)
    # No Python ran anywhere while the call slept, so one gap spans the whole sleep.
    assert max(b - a for a, b in itertools.pairwise(ticks)) >= 0.18


def test_the_usual_binding_lets_them_run():
    ticks, start, end = _ticks_around_a_sleep(baseline.bind)
    assert sum(start + 0.02 < tick < end - 0.02 for tick in ticks) > 1
