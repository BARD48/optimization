import asyncio
import contextlib
import email.parser
import http.client
import io
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from velopt.io.streamed_member import (
    Member,
    Source,
    SourceSizeError,
    base64_body,
    baseline,
    multipart_body,
)

DATA = bytes(range(256)) * 3 + b"\r\n--x\x00"


class Trickle(io.BytesIO):
    """Gives at most ``most`` bytes for each read."""

    def __init__(self, data, most=5):
        super().__init__(data)
        self.most = most

    def read(self, size=-1):
        return super().read(min(size, self.most))


class Opened:
    """A source that remembers its streams."""

    def __init__(self, data, size=None):
        self.data, self.streams = data, []
        self.source = Source(len(data) if size is None else size, self.open)

    def open(self):
        self.streams.append(Trickle(self.data))
        return self.streams[-1]

    def all_closed(self):
        return all(stream.closed for stream in self.streams)


@pytest.mark.parametrize("size", [0, 1, 2, 3, 4, 11, 12, 13, len(DATA)])
@pytest.mark.parametrize("block", [3, 7, 12, 1 << 16])
def test_the_json_body_is_the_one_built_whole(size, block):
    document = {"é": "ü", "data": Member('data:"x";base64,'), "rest": [1.5, None]}
    for options in ({}, {"ensure_ascii": False, "separators": (",", ":")}, {"indent": 2}):
        opened = Opened(DATA[:size])
        body = base64_body(document, opened.source, block=block, **options)
        whole = baseline.base64_body(document, DATA[:size], **options)
        assert b"".join(body) == whole
        assert b"".join(body) == whole  # a second time
        assert body.length == len(whole)
        assert len(opened.streams) == 2 and opened.all_closed()


def test_only_the_last_piece_of_base64_is_padded():
    pieces = list(base64_body([Member()], Source.from_bytes(DATA[:100]), block=10))
    assert all(b"=" not in piece for piece in pieces[:-2])
    assert pieces[-2].endswith(b"=")


@pytest.mark.parametrize("size", [0, 1, 9, len(DATA)])
@pytest.mark.parametrize("block", [1, 4, 1 << 16])
def test_the_form_is_the_one_built_whole_and_can_be_read(size, block):
    fields = [("language", "en"), ("note", "two\r\nlines é")]
    opened = Opened(DATA[:size])
    body = multipart_body(
        fields, opened.source, name="file", filename="a.bin", boundary="B1", block=block
    )
    whole = baseline.multipart_body(
        fields, DATA[:size], name="file", filename="a.bin", boundary="B1"
    )
    assert b"".join(body) == whole
    assert body.length == len(whole) and opened.all_closed()
    message = email.parser.BytesParser().parsebytes(
        f"Content-Type: {body.content_type}\r\n\r\n".encode() + whole
    )
    parts = message.get_payload()
    assert [part.get_payload(decode=True) for part in parts] == [
        b"en",
        "two\r\nlines é".encode(),
        DATA[:size],
    ]


def test_names_are_escaped_and_bad_arguments_refused():
    source = Source.from_bytes(b"x")
    body = multipart_body([], source, name='a"b', filename="c\r\nd")
    head = next(iter(body))
    assert b'name="a%22b"; filename="c%0D%0Ad"' in head
    for arguments in ({"boundary": "a b"}, {"file_type": "a\r\nb"}, {"block": 0}):
        with pytest.raises(ValueError):
            multipart_body([], source, name="f", filename="f", **arguments)
    for fields, name in (([("a", "has --B1 in it")], "f"), ([], "--B1")):
        with pytest.raises(ValueError, match="boundary"):
            multipart_body(fields, source, name=name, filename="f", boundary="B1")
    with pytest.raises(ValueError):
        base64_body([Member()], source, block=2)
    for document in ({}, [Member(), Member()]):
        with pytest.raises(ValueError, match="members"):
            base64_body(document, source)
    with pytest.raises(TypeError):
        base64_body([Member(), object()], source)
    with pytest.raises(ValueError):
        Source(-1, io.BytesIO)


@pytest.mark.parametrize("block", [1, 3, 1000])
def test_the_boundary_in_the_content_is_found_across_pieces(block):
    for content in (b"--B1", b"abc\r\n--B1--\r\nrest"):
        opened = Opened(content)
        body = multipart_body([], opened.source, name="f", filename="f", boundary="B1", block=block)
        with pytest.raises(ValueError, match="boundary"):
            list(body)
        assert opened.all_closed()


@pytest.mark.parametrize(("data", "size"), [(b"abc", 4), (b"", 1), (b"abcd", 3), (b"a", 0)])
def test_a_wrong_size_never_gives_a_complete_body(data, size):
    opened = Opened(data, size)
    body = base64_body([Member()], opened.source, block=3)
    sent = []
    with pytest.raises(SourceSizeError):
        for piece in body:
            sent.append(piece)
    assert len(b"".join(sent)) < body.length
    assert opened.all_closed()


def test_stopping_early_closes_the_source():
    opened = Opened(DATA)
    with contextlib.closing(iter(base64_body([Member()], opened.source, block=30))) as pieces:
        next(pieces)
        next(pieces)
        assert not opened.all_closed()
    assert opened.all_closed()


def test_a_source_that_cannot_open_fails_before_the_head():
    def broken():
        raise FileNotFoundError("gone")

    with pytest.raises(FileNotFoundError):
        next(iter(base64_body([Member()], Source(3, broken))))


def test_async_iteration_gives_the_same_bytes_and_closes():
    async def run():
        opened = Opened(DATA)
        body = base64_body([Member()], opened.source, block=300)
        got = b"".join([piece async for piece in body])
        assert got == baseline.base64_body([Member()], DATA)
        async with contextlib.aclosing(body.__aiter__()) as pieces:
            await anext(pieces)
        assert len(opened.streams) == 2 and opened.all_closed()

    asyncio.run(asyncio.wait_for(run(), 10))


def test_cancelling_in_the_middle_of_a_read_closes_afterwards():
    reading, go = threading.Event(), threading.Event()

    class Slow(io.BytesIO):
        def read(self, size=-1):
            reading.set()
            assert go.wait(5)
            return super().read(size)

    stream = Slow(b"abcdef")

    async def run():
        body = base64_body([Member()], Source(6, lambda: stream), block=3)

        async def consume():
            async for _ in body:
                pass

        task = asyncio.create_task(consume())
        assert await asyncio.to_thread(reading.wait, 5)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        assert not stream.closed  # a thread is still inside the read
        go.set()
        while not stream.closed:
            await asyncio.sleep(0)

    asyncio.run(asyncio.wait_for(run(), 10))


class Server(ThreadingHTTPServer):
    def __init__(self):
        super().__init__(("127.0.0.1", 0), Handler)
        self.received = []  # (declared, body)
        self.done = threading.Semaphore(0)


class Handler(BaseHTTPRequestHandler):
    timeout = 5

    def do_POST(self):
        declared = int(self.headers["Content-Length"])
        body = self.rfile.read(declared)  # shorter if the client hangs up
        self.server.received.append((declared, body))
        self.server.done.release()
        if len(body) == declared:
            self.send_response(503 if len(self.server.received) == 1 else 200)
            self.send_header("Content-Length", "0")
            self.end_headers()

    def log_message(self, format, *args):
        pass


@pytest.fixture
def server():
    server = Server()
    thread = threading.Thread(target=server.serve_forever, args=(0.01,))
    thread.start()
    yield server
    server.shutdown()
    server.server_close()
    thread.join(10)


def post(server, body):
    connection = http.client.HTTPConnection(*server.server_address[:2], timeout=5)
    try:
        connection.request("POST", "/", body=body, headers=body.headers)
        return connection.getresponse().status
    finally:
        connection.close()


def test_a_server_gets_the_same_bytes_at_each_attempt(server, tmp_path):
    path = tmp_path / "f.bin"
    path.write_bytes(DATA * 200)
    body = base64_body({"file": Member()}, Source.from_path(path))
    assert [post(server, body), post(server, body)] == [503, 200]
    whole = baseline.base64_body({"file": Member()}, DATA * 200)
    assert server.received == [(len(whole), whole)] * 2
    assert json.loads(whole)["file"]


def test_a_server_never_gets_a_full_body_from_a_wrong_size(server):
    body = multipart_body(
        [], Source(100, lambda: io.BytesIO(b"x" * 101)), name="f", filename="f", block=10
    )
    with pytest.raises(SourceSizeError):
        post(server, body)
    assert server.done.acquire(timeout=5)
    declared, got = server.received[0]
    assert len(got) < declared == body.length
