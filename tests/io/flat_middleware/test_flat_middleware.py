import asyncio
import contextvars

import pytest

from velopt.io.flat_middleware import ResponseLayer, wrap_responses
from velopt.io.flat_middleware.baseline import wrap_with_tasks
from velopt.io.flat_middleware.benchmark import SUITE

BOTH = pytest.mark.parametrize("wrap", [wrap_with_tasks, wrap_responses])
PIECES = [b"one", b"", b"\x00\xff" * 50]


def started(headers=((b"a", b"1"), (b"a", b"2")), status=201):
    return {"type": "http.response.start", "status": status, "headers": headers}


def body(data, more=True):
    return {"type": "http.response.body", "body": data, "more_body": more}


async def streaming(scope, receive, send):
    await send(started())
    for piece in PIECES:
        await send(body(piece))
    await send(body(b"", False))


def serve(app, incoming=(), kind="http", send=None):
    """Run one request and return what the server was asked to send."""
    sent = []
    waiting = list(incoming)

    async def receive():
        return waiting.pop(0) if waiting else {"type": "http.disconnect"}

    async def collect(message):
        sent.append(message)

    async def main():
        await asyncio.wait_for(app({"type": kind, "path": "/"}, receive, send or collect), 5)
        assert len(asyncio.all_tasks()) == 1  # nothing was left behind

    asyncio.run(main())
    return sent


def recorder(log, name, *, headers=()):
    """A layer that writes down everything it sees under its name."""

    class Recorder(ResponseLayer):
        def __init__(self, scope):
            super().__init__(scope)
            log.append((name, "made"))

        def received(self, message):
            log.append((name, message["type"]))

        def start(self, status, given):
            log.append((name, "start", status, list(given)))
            return [*given, *headers]

        def body(self, data):
            log.append((name, "body", data))

        def end(self, error):
            log.append((name, "end", error))

    return Recorder


@BOTH
def test_without_changes_every_message_arrives_as_it_was_sent(wrap):
    plain = serve(streaming)
    layered = serve(wrap(streaming, ResponseLayer, ResponseLayer))
    assert [dict(m, headers=list(m.get("headers", ()))) for m in layered] == [
        dict(m, headers=list(m.get("headers", ()))) for m in plain
    ]


@BOTH
def test_the_order_is_the_one_that_was_written(wrap):
    log = []

    async def app(scope, receive, send):
        await receive()
        await send(started([]))
        await send(body(b"x", False))

    outer = recorder(log, "outer", headers=[(b"outer", b"")])
    inner = recorder(log, "inner", headers=[(b"inner", b"")])
    sent = serve(wrap(app, outer, inner), [{"type": "http.request"}])
    assert sent[0]["headers"] == [(b"inner", b""), (b"outer", b"")]
    of = {name: [entry[1:] for entry in log if entry[0] == name] for name in ("outer", "inner")}
    events = ["made", "http.request", "start", "body", "end"]
    assert [e[0] for e in of["outer"]] == [e[0] for e in of["inner"]] == events
    assert [e[0] for e in log if e[1] in ("made", "http.request")] == ["outer", "inner"] * 2
    assert [e[0] for e in log if e[1] in ("start", "body", "end")] == ["inner", "outer"] * 3
    assert of["outer"][2] == ("start", 201, [(b"inner", b"")])


def test_no_task_is_made_and_the_context_is_that_of_the_server():
    here = contextvars.ContextVar("here", default="unset")
    seen = []

    async def app(scope, receive, send):
        seen.append(asyncio.current_task())
        here.set("application")
        await streaming(scope, receive, send)

    async def main():
        layered = wrap_responses(app, ResponseLayer, ResponseLayer)

        async def send(message):
            seen.append(asyncio.current_task())

        await layered({"type": "http"}, None, send)
        assert set(seen) == {asyncio.current_task()} and here.get() == "application"

    asyncio.run(main())


def test_a_piece_is_with_the_server_before_the_next_one_is_made():
    order = []

    async def app(scope, receive, send):
        await send(started())
        for number in range(3):
            order.append(("made", number))
            await send(body(b"%d" % number))

    async def send(message):
        await asyncio.sleep(0)
        if "body" in message:
            order.append(("sent", int(message["body"])))

    serve(wrap_responses(app, *[ResponseLayer] * 4), send=send)
    assert order == [(what, n) for n in range(3) for what in ("made", "sent")]


@BOTH
def test_an_error_of_the_application_arrives_as_the_same_object(wrap):
    log, failure = [], LookupError("no data")

    async def app(scope, receive, send):
        await send(started())
        raise failure

    with pytest.raises(LookupError) as caught:
        serve(wrap(app, recorder(log, "outer"), recorder(log, "inner")))
    assert caught.value is failure
    assert [e for e in log if e[1] == "end"] == [
        ("inner", "end", failure),
        ("outer", "end", failure),
    ]


def test_an_error_of_the_server_reaches_the_application():
    seen = []

    async def app(scope, receive, send):
        try:
            await streaming(scope, receive, send)
        except ConnectionResetError as error:
            seen.append(error)
            raise

    async def send(message):
        raise ConnectionResetError("client went away")

    with pytest.raises(ConnectionResetError) as caught:
        serve(wrap_responses(app, ResponseLayer, ResponseLayer), send=send)
    assert seen == [caught.value]


def test_the_application_sees_that_the_client_left():
    log, seen = [], []

    async def app(scope, receive, send):
        while (message := await receive())["type"] != "http.disconnect":
            seen.append(message)

    serve(wrap_responses(app, recorder(log, "layer")), [{"type": "http.request", "body": b"x"}])
    assert seen == [{"type": "http.request", "body": b"x"}]
    assert [e[1] for e in log] == ["made", "http.request", "http.disconnect", "end"]


@BOTH
def test_cancelling_the_server_task_cancels_the_application(wrap):
    log, cleaned = [], []

    async def main():
        waiting = asyncio.Event()

        async def app(scope, receive, send):
            try:
                waiting.set()
                await asyncio.Event().wait()
            finally:
                cleaned.append(True)

        async def send(message):
            raise AssertionError("nothing to send")

        layered = wrap(app, recorder(log, "outer"), recorder(log, "inner"))
        task = asyncio.create_task(layered({"type": "http"}, None, send))
        await asyncio.wait_for(waiting.wait(), 5)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await asyncio.wait_for(task, 5)
        assert len(asyncio.all_tasks()) == 1

    asyncio.run(main())
    assert cleaned == [True]
    assert [(e[0], type(e[2])) for e in log if e[1] == "end"] == [
        ("inner", asyncio.CancelledError),
        ("outer", asyncio.CancelledError),
    ]


def test_an_error_in_a_layer_is_raised_where_the_application_waits():
    class Refuses(ResponseLayer):
        def body(self, data):
            raise ValueError("too much")

    seen, log = [], []

    async def app(scope, receive, send):
        try:
            await streaming(scope, receive, send)
        except ValueError as error:
            seen.append(str(error))
            raise

    with pytest.raises(ValueError, match="too much"):
        serve(wrap_responses(app, recorder(log, "outer"), Refuses))
    assert seen == ["too much"] and log[-1][:2] == ("outer", "end")


def test_every_layer_is_ended_even_if_one_fails_at_that():
    class Bad(ResponseLayer):
        def end(self, error):
            raise OSError("log is full")

    log = []
    layers = (recorder(log, "outer"), Bad, recorder(log, "inner"))
    with pytest.raises(OSError, match="log is full"):
        serve(wrap_responses(streaming, *layers))
    assert [e[0] for e in log if e[1] == "end"] == ["inner", "outer"]

    async def broken(scope, receive, send):
        raise LookupError("the real problem")

    with pytest.raises(LookupError, match="the real problem") as caught:
        serve(wrap_responses(broken, *layers))
    assert "log is full" in caught.value.__notes__[0]


def test_a_layer_that_cannot_be_made_ends_those_before_it():
    log = []

    def broken(scope):
        raise KeyError("no user")

    with pytest.raises(KeyError, match="no user"):
        serve(wrap_responses(streaming, recorder(log, "outer"), broken))
    assert [e[1] for e in log] == ["made", "end"]


@BOTH
def test_other_connections_pass_by_the_layers(wrap):
    log = []

    async def app(scope, receive, send):
        await send({"type": "websocket.accept"})

    assert serve(wrap(app, recorder(log, "x")), kind="websocket") == [{"type": "websocket.accept"}]
    assert log == []


def test_messages_of_other_kinds_and_missing_fields_pass():
    log = []

    async def app(scope, receive, send):
        await send({"type": "http.response.start", "status": 204})
        await send({"type": "http.response.body"})
        await send({"type": "http.response.trailers", "headers": []})

    sent = serve(wrap_responses(app, recorder(log, "x")))
    assert sent == [
        {"type": "http.response.start", "status": 204, "headers": []},
        {"type": "http.response.body"},
        {"type": "http.response.trailers", "headers": []},
    ]
    assert ("x", "body", b"") in log


def test_state_belongs_to_one_request():
    totals = []

    class Count(ResponseLayer):
        size = 0

        def body(self, data):
            self.size += len(data)

        def end(self, error):
            totals.append((self.scope["n"], self.size))

    async def app(scope, receive, send):
        for _ in range(scope["n"]):
            await asyncio.sleep(0)
            await send(body(b"12"))

    async def main():
        layered = wrap_responses(app, Count)

        async def send(message):
            await asyncio.sleep(0)

        await asyncio.gather(*(layered({"type": "http", "n": n}, None, send) for n in range(20)))

    asyncio.run(main())
    assert sorted(totals) == [(n, 2 * n) for n in range(20)]


def test_no_layers_changes_nothing():
    assert serve(wrap_responses(streaming))[1:] == serve(streaming)[1:]


def test_tasks_in_the_benchmark():
    usual, flat = (variant.run(SUITE.datasets["small"]()) for variant in SUITE.variants)
    assert usual.tasks == 20 * 4 and flat.tasks == 0
    assert SUITE.equivalent(usual, flat) and len(flat.log) == 20
