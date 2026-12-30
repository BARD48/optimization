import hashlib
import random
import socket
import threading

import pytest

from velopt.bench.servers import Cut, LocalServer, Reply
from velopt.io.bounded_download import (
    DownloadError,
    DownloadTimeout,
    DownloadTooLarge,
    baseline,
    download,
)
from velopt.io.bounded_download.optimized import _follow

DATA = random.Random(1).randbytes(200_000)


class Clock:
    now = 50.0

    def __call__(self):
        return self.now


def pieces(data, size=7000):
    return (data[at : at + size] for at in range(0, len(data), size))


def left_in(folder):
    return sorted(entry.name for entry in folder.iterdir())


@pytest.mark.parametrize("chunked", [False, True])
def test_same_file_as_reading_it_whole(tmp_path, chunked):
    def handle(request):
        return Reply(pieces(DATA) if chunked else DATA, headers={"Content-Type": "a/b"})

    with LocalServer(handle) as server:
        usual = baseline.download(server.url("/x"), tmp_path / "a", max_bytes=1 << 20)
        result = download(server.url("/x"), tmp_path / "b", max_bytes=1 << 20)
        assert (result.size, result.sha256, result.url, result.content_type) == (
            usual.size,
            usual.sha256,
            usual.url,
            usual.content_type,
        )
        assert result.sha256 == hashlib.sha256(DATA).hexdigest()
        assert (tmp_path / "a").read_bytes() == (tmp_path / "b").read_bytes() == DATA
        assert left_in(tmp_path) == ["a", "b"]


@pytest.mark.parametrize("chunked", [False, True])
@pytest.mark.parametrize("size", [0, 1, 7000, 100_000])
def test_the_limit_is_exact(tmp_path, size, chunked):
    def handle(request):
        body = DATA[: int(request.path[1:])]
        return Reply(pieces(body) if chunked else body)

    with LocalServer(handle) as server:
        assert download(server.url(f"/{size}"), tmp_path / "x", max_bytes=size).size == size
        with pytest.raises(DownloadTooLarge):
            download(server.url(f"/{size + 1}"), tmp_path / "y", max_bytes=size)
    assert left_in(tmp_path) == ["x"]


def test_a_declared_size_is_refused_before_the_body(tmp_path):
    refused = threading.Event()

    def body():
        assert refused.wait(5)
        yield b"x"

    reply = Reply(body(), headers={"Content-Length": "1000000000000"})
    with LocalServer(lambda request: reply) as server:
        with pytest.raises(DownloadTooLarge, match="declared"):
            download(server.url(), tmp_path / "x", max_bytes=1 << 20)
        refused.set()
    assert left_in(tmp_path) == []


def test_an_endless_answer_is_left_early(tmp_path):
    def flood():
        while True:
            yield bytes(1 << 16)

    with LocalServer(lambda request: Reply(flood())) as server, pytest.raises(DownloadTooLarge):
        download(server.url(), tmp_path / "x", max_bytes=100_000)
    assert left_in(tmp_path) == []


@pytest.mark.parametrize("before", [b"", b"some bytes"])
def test_silence_ends_the_download(tmp_path, before):
    done = threading.Event()

    def body():
        yield before
        assert done.wait(5)

    def handle(request):
        if not before:
            assert done.wait(5)
        return Reply(body())

    with LocalServer(handle) as server:
        with pytest.raises(DownloadTimeout, match="silent"):
            download(server.url(), tmp_path / "x", max_bytes=100, stall=0.05)
        done.set()
    assert left_in(tmp_path) == []


def test_a_dripping_body_meets_the_deadline(tmp_path):
    clock, sent = Clock(), []

    def drip():
        while True:
            clock.now += 10
            sent.append(1)
            yield b"x"

    with (
        LocalServer(lambda request: Reply(drip())) as server,
        pytest.raises(DownloadTimeout, match="deadline"),
    ):
        download(server.url(), tmp_path / "x", max_bytes=1 << 40, deadline=60, clock=clock)
    assert left_in(tmp_path) == []


def test_dripping_headers_meet_the_deadline_too(tmp_path):
    clock = Clock()
    with socket.create_server(("127.0.0.1", 0)) as listener:

        def serve():
            connection, _ = listener.accept()
            with connection:
                connection.recv(4096)
                try:
                    connection.sendall(b"HTTP/1.1 200 OK\r\n")
                    for _ in range(20):  # beyond the deadline, but far below the limit of headers
                        clock.now += 10
                        connection.sendall(b"X-More: yes\r\n")
                    connection.recv(1)  # the headers never end; wait until the client gives up
                except OSError:
                    return

        thread = threading.Thread(target=serve)
        thread.start()
        port = listener.getsockname()[1]
        with pytest.raises(DownloadTimeout, match="deadline"):
            download(
                f"http://127.0.0.1:{port}/", tmp_path / "x", max_bytes=9, deadline=60, clock=clock
            )
        thread.join(5)
        assert not thread.is_alive()


def cut():
    yield b"part"
    raise Cut


@pytest.mark.parametrize(
    ("reply", "reason"),
    [
        (Reply(b"abc", headers={"Content-Length": "10"}), "cut after 3 of 10"),
        (Reply(b"no", 404), "status 404"),
        (Reply(b"part", 206), "status 206"),
        (Reply(b"", 302), "without an address"),
        (Reply(b"", 302, {"Location": "ftp://127.0.0.1/x"}), "not an http address"),
        (Reply(b"", 302, {"Location": "http://127.0.0.1:99999/"}), "not a usable address"),
        (Reply(b"", 302, {"Location": "http://[::1/"}), "redirected to"),
    ],
)
def test_bad_answers_are_errors(tmp_path, reply, reason):
    (tmp_path / "x").write_bytes(b"old")
    with LocalServer(lambda request: reply) as server, pytest.raises(DownloadError, match=reason):
        download(server.url(), tmp_path / "x", max_bytes=100)
    assert (tmp_path / "x").read_bytes() == b"old" and left_in(tmp_path) == ["x"]


def test_a_cut_in_the_chunks_is_an_error(tmp_path):
    with (
        LocalServer(lambda request: Reply(cut())) as server,
        pytest.raises(DownloadError, match="IncompleteRead"),
    ):
        download(server.url(), tmp_path / "x", max_bytes=100)
    assert left_in(tmp_path) == []


def test_no_server_is_a_download_error(tmp_path):
    with socket.create_server(("127.0.0.1", 0)) as listener:
        port = listener.getsockname()[1]
    with pytest.raises(DownloadError):
        download(f"http://127.0.0.1:{port}/", tmp_path / "x", max_bytes=1, deadline=0.2)


def test_redirects_are_followed_and_counted(tmp_path):
    def handle(request):
        left = int(request.path.strip("/").split("?")[0])
        return Reply(b"end") if not left else Reply(b"", 302, {"Location": f"{left - 1}?a b=\xe9"})

    with LocalServer(handle) as server:
        result = download(server.url("/3"), tmp_path / "x", max_bytes=9, max_redirects=3)
        assert result.size == 3 and result.url == server.url("/0?a%20b=%E9")
        with pytest.raises(DownloadError, match="more than 3 redirects"):
            download(server.url("/4"), tmp_path / "x", max_bytes=9, max_redirects=3)


def test_credentials_stay_with_their_origin(tmp_path):
    seen = []

    def handle(request):
        seen.append({k.lower(): v for k, v in request.headers.items()})
        return Reply(b"ok")

    private = {"authorization": "secret", "Cookie": "id=1", "X-Api-Key": "k", "Accept": "*/*"}
    with LocalServer(handle) as other:

        def first(request):
            here = request.path == "/here"
            return Reply(b"", 302, {"Location": "/away" if here else other.url()})

        with LocalServer(lambda r: (handle(r), first(r))[1]) as server:
            download(server.url("/here"), tmp_path / "x", max_bytes=9, headers=private)
    names = ("authorization", "cookie", "x-api-key", "accept")
    assert [[name in headers for name in names] for headers in seen] == [
        [True, True, True, True],
        [True, True, True, True],
        [False, False, False, True],
    ]


def test_a_redirect_out_of_tls_is_refused():
    with pytest.raises(DownloadError, match="from https to http"):
        _follow("https://a/", "http://a/", {})
    assert _follow("https://a/x/", "../y", {"Cookie": "c"}) == ("https://a/y", {"Cookie": "c"})
    assert _follow("http://a/", "https://a/", {"Cookie": "c"}) == ("https://a/", {})


def test_errors_of_the_disk_are_passed_on(tmp_path):
    with LocalServer(lambda request: b"x") as server, pytest.raises(FileNotFoundError):
        download(server.url(), tmp_path / "missing" / "x", max_bytes=9)


@pytest.mark.parametrize(
    "options", [{"max_bytes": -1}, {"deadline": 0}, {"stall": 0}, {"max_redirects": -1}]
)
def test_wrong_limits(tmp_path, options):
    with pytest.raises(ValueError):
        download("http://127.0.0.1/", tmp_path / "x", **{"max_bytes": 1, **options})
