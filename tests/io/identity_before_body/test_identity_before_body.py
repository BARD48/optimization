import asyncio

import pytest

from velopt.io.identity_before_body import BodyRejected, head_gate
from velopt.io.identity_before_body.baseline import read_then_check


async def reader(scope, receive, send):
    size = 0
    while True:
        message = await receive()
        size += len(message.get("body", b""))
        if not message.get("more_body"):
            break
    await send({"type": "http.response.start", "status": 201, "headers": []})
    await send({"type": "http.response.body", "body": str(size).encode()})


def call(pieces, headers=(), wrap=head_gate, status=None, **options):
    """Returns (status, headers of the answer, number of receive calls)."""
    options.setdefault("max_body", 100)
    left, sent, reads = list(pieces), [], []

    async def receive():
        reads.append(1)
        body = left.pop(0)
        return {"type": "http.request", "body": body, "more_body": bool(left)}

    async def send(message):
        sent.append(message)

    async def main():
        app = wrap(reader, identify=lambda h: status, **options)
        raw = [(k.encode(), v.encode("latin-1")) for k, v in headers]
        await asyncio.wait_for(app({"type": "http", "headers": raw}, receive, send), 5)

    asyncio.run(main())
    return sent[0]["status"], dict(sent[0]["headers"]), len(reads)


def closed(answer):
    return answer.get(b"connection") == b"close"


def test_accepted_bodies_are_read_whole_chunked_or_not():
    assert call([b"ab", b"c"], [("content-length", "3")])[::2] == (201, 2)
    assert call([b"ab", b"c"], [("transfer-encoding", "chunked")])[0] == 201


def test_a_refused_large_body_is_not_read_and_the_connection_closes():
    status, headers, reads = call([b"x" * 50], [("content-length", "50")], status=401, drain=10)
    assert (status, reads, closed(headers)) == (401, 0, True)
    status, headers, reads = call([b"x"], [("content-length", "101")], drain=10)
    assert (status, reads, closed(headers)) == (413, 0, True)


def test_a_small_rest_is_drained_and_the_connection_kept():
    status, headers, reads = call([b"abc", b"d"], [("content-length", "4")], status=403)
    assert (status, reads, closed(headers)) == (403, 2, False)


def test_an_unknown_size_is_drained_only_within_the_bound():
    status, headers, reads = call([b"x" * 8] * 9, status=401, drain=20)
    assert (status, reads, closed(headers)) == (401, 3, True)


def test_a_slow_drain_is_given_up():
    async def main():
        sent = []

        async def never():
            await asyncio.Event().wait()

        async def send(message):
            sent.append(message)

        app = head_gate(reader, identify=lambda h: 401, max_body=10, drain_timeout=0.01)
        await asyncio.wait_for(app({"type": "http", "headers": []}, never, send), 5)
        return dict(sent[0]["headers"])

    assert closed(asyncio.run(main()))


def test_no_body_is_asked_for_when_the_caller_waits_for_permission():
    headers = [("content-length", "4"), ("expect", "100-continue")]
    status, answer, reads = call([b"abcd"], headers, status=401)
    assert (status, reads, closed(answer)) == (401, 0, True)


@pytest.mark.parametrize(
    "headers",
    [
        [("content-length", "3"), ("content-length", "4")],
        [("content-length", "3, 4")],
        [("content-length", "3"), ("transfer-encoding", "chunked")],
        [("content-length", "-3")],
        [("content-length", "\u00b3")],
    ],
)
def test_contradicting_or_malformed_lengths_are_refused_unread(headers):
    status, answer, reads = call([b"abc"], headers)
    assert (status, reads, closed(answer)) == (400, 0, True)


@pytest.mark.parametrize(
    ("pieces", "headers", "expected"),
    [
        ([b"x" * 60, b"x" * 60], [], 413),
        ([b"abc", b"def"], [("content-length", "4")], 400),
        ([b"ab"], [("content-length", "4")], 400),
    ],
)
def test_the_declared_size_is_not_trusted(pieces, headers, expected):
    status, answer, _ = call(pieces, headers)
    assert status == expected and closed(answer)


def test_an_answer_already_begun_is_not_replaced():
    async def early(scope, receive, send):
        await send({"type": "http.response.start", "status": 200, "headers": []})
        await receive()

    async def main():
        async def receive():
            return {"type": "http.request", "body": b"x" * 9}

        async def send(message):
            pass

        app = head_gate(early, identify=lambda h: None, max_body=1)
        await app({"type": "http", "headers": []}, receive, send)

    with pytest.raises(BodyRejected):
        asyncio.run(main())


def test_an_async_identify_other_scopes_and_bad_options():
    async def main():
        seen = []

        async def app(scope, receive, send):
            seen.append(scope["type"])

        async def refuse(headers):
            return 401

        sent = []

        async def send(message):
            sent.append(message)

        async def receive():
            return {"type": "http.request"}

        gated = head_gate(app, identify=refuse, max_body=1)
        await gated({"type": "lifespan"}, receive, send)
        await gated({"type": "http", "headers": []}, receive, send)
        return seen, sent[0]["status"]

    assert asyncio.run(main()) == (["lifespan"], 401)
    for options in ({"max_body": -1}, {"max_body": 1, "drain": -1}):
        with pytest.raises(ValueError):
            head_gate(reader, identify=lambda h: None, **options)


def test_the_baseline_answers_the_same_and_reads_everything():
    for status, pieces in [(401, [b"ab", b"c"]), (None, [b"abc"])]:
        usual = call(pieces, wrap=read_then_check, status=status)
        assert usual[0] == call(pieces, status=status)[0] and usual[2] == len(pieces)
