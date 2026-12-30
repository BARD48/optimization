import asyncio
import json
import threading

import pytest

from velopt.native.decline_to_python import NativeFirst, baseline, native_function, optimized


class Once:
    """A body that can be read one time."""

    def __init__(self, body):
        self.body, self.reads = body, 0

    def __call__(self):
        self.reads += 1
        if self.reads > 1:
            raise EOFError("the body is gone")
        return self.body


def digits_only(body):
    if body == b"broken":
        raise OverflowError("a fault in the fast route")
    return int(body) if body.isdigit() else None


def general(body):
    return int(body.strip(b" x"))


@pytest.mark.parametrize(
    ("native", "body", "answer", "route"),
    [
        (digits_only, b"12", 12, "native"),
        (digits_only, b"0", 0, "native"),  # an answer that is false is an answer
        (digits_only, b" 12 ", 12, "declined"),
        (None, b"12", 12, "absent"),
    ],
)
def test_one_read_one_answer_one_count(native, body, answer, route):
    dispatcher, source = NativeFirst(native, general), Once(body)
    assert dispatcher(source) == answer
    assert source.reads == 1
    assert dispatcher.counts() == {route: 1}


def test_the_usual_way_reads_twice():
    with pytest.raises(EOFError):
        baseline.native_or_again(Once(b" 12 "), digits_only, general)


def test_both_routes_get_the_same_object():
    seen = []
    body = b"a body"
    dispatcher = NativeFirst(
        lambda given: seen.append(given), lambda given: seen.append(given) or 1
    )
    assert dispatcher(lambda: body) == 1
    assert len(seen) == 2 and seen[0] is body and seen[1] is body


def test_an_exception_of_the_fast_route_is_a_reason_and_not_an_answer():
    dispatcher = NativeFirst(digits_only, len)
    assert dispatcher(lambda: b"broken") == 6
    assert dispatcher.counts() == {"failed: OverflowError": 1}


def test_an_exception_of_the_general_route_is_passed_on_and_counted():
    dispatcher = NativeFirst(digits_only, general)
    for _ in range(2):
        with pytest.raises(ValueError, match="invalid literal"):
            dispatcher(lambda: b"twelve")
    assert dispatcher.counts() == {"declined": 2}


def test_an_exception_of_the_read_is_passed_on_and_nothing_is_counted():
    def fail():
        raise ConnectionResetError

    dispatcher = NativeFirst(digits_only, general)
    with pytest.raises(ConnectionResetError):
        dispatcher(fail)
    assert dispatcher.counts() == {}


@pytest.mark.parametrize("kind", [KeyboardInterrupt, SystemExit, asyncio.CancelledError])
def test_cancellation_is_not_taken_for_declining(kind):
    def cancelled(body):
        raise kind

    called = []
    dispatcher = NativeFirst(cancelled, called.append)
    with pytest.raises(kind):
        dispatcher(lambda: b"1")
    assert called == [] and dispatcher.counts() == {}


def test_counters_add_up_when_threads_share_the_dispatcher():
    dispatcher = NativeFirst(digits_only, general)
    bodies = [b"1", b" 2", b"3", b"x4"]
    barrier = threading.Barrier(8, timeout=10)
    totals = []

    def work():
        barrier.wait()
        totals.append(sum(dispatcher.answer(body) for _ in range(300) for body in bodies))

    threads = [threading.Thread(target=work, daemon=True) for _ in range(8)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(10)
    assert totals == [3000] * 8
    assert dispatcher.counts() == {"native": 4800, "declined": 4800}


def test_the_snapshot_is_a_copy():
    dispatcher = NativeFirst(None, len)
    dispatcher.counts()["absent"] = 99
    assert dispatcher.counts() == {}


def test_native_function_looks_the_extension_up_each_time(monkeypatch):
    class Extension:
        double = staticmethod(lambda n: 2 * n)

    monkeypatch.setattr(optimized, "_native", Extension)
    assert native_function("double")(4) == 8
    assert native_function("missing") is None
    monkeypatch.setattr(optimized, "_native", None)
    assert native_function("double") is None


def test_with_the_real_extension():
    find = native_function("find_member")
    if find is None:
        pytest.skip("the compiled extension velopt._native is not installed")

    def native(body):
        span = find(body, "id")
        return None if span is None else json.loads(body[slice(*span)])

    dispatcher = NativeFirst(native, lambda body: json.loads(body)["id"])
    deep = b'{"id": 2, "x": ' + b"[" * 300 + b"]" * 300 + b"}"
    assert [dispatcher(Once(body)) for body in (b'{"id": 1}', deep)] == [1, 2]
    with pytest.raises(json.JSONDecodeError):
        dispatcher(Once(b'{"id": 3'))
    assert dispatcher.counts() == {"native": 1, "declined": 2}
