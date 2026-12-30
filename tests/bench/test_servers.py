import http.client
import threading

import pytest

from velopt.bench.servers import Cut, LocalServer, Reply, ask


def echo(request):
    return Reply(request.body or request.path.encode(), headers={"X-Method": request.method})


def test_it_answers_and_counts():
    with LocalServer(echo) as server:
        first = ask(server.url("/a?b=c"))
        second = ask(server.url("/"), "POST", body=b"hello")
        assert (first.status, first.body, first.headers["x-method"]) == (200, b"/a?b=c", "GET")
        assert second.body == b"hello"
        assert (server.connections, server.requests, server.received) == (2, 2, 5)
        assert server.sent > len(first.body) + len(second.body)
        server.reset()
        assert (server.connections, server.requests, server.sent, server.received) == (0, 0, 0, 0)


def test_one_connection_serves_many_requests_in_both_framings():
    def handle(request):
        return Reply(iter([b"ab", b"", b"cd"])) if request.path == "/chunks" else b"whole"

    with LocalServer(handle) as server:
        connection = http.client.HTTPConnection(server.host, server.port, timeout=5)
        for path, expected in [("/chunks", b"abcd"), ("/x", b"whole")] * 3:
            connection.request("GET", path)
            assert connection.getresponse().read() == expected
        connection.request("HEAD", "/x")
        reply = connection.getresponse()
        assert reply.headers["Content-Length"] == "5" and reply.read() == b""
        connection.request(
            "POST",
            "/",
            body=iter([b"12", b"345"]),
            encode_chunked=True,
            headers={"Transfer-Encoding": "chunked"},
        )
        assert connection.getresponse().read() == b"whole"
        connection.close()
        assert (server.connections, server.requests, server.received) == (1, 8, 5)


def test_a_status_without_a_body():
    with LocalServer(lambda request: Reply(b"ignored", 304, {"ETag": '"1"'})) as server:
        answer = ask(server.url())
        assert (answer.status, answer.body, answer.headers["etag"]) == (304, b"", '"1"')


def test_it_can_cut_and_lie():
    def broken():
        yield b"some"
        raise Cut

    replies = {
        "/silent": lambda: (_ for _ in ()).throw(Cut()),
        "/chunks": lambda: Reply(broken()),
        "/short": lambda: Reply(b"abc", headers={"Content-Length": "10"}),
    }
    with LocalServer(lambda request: replies[request.path]()) as server:
        with pytest.raises(http.client.RemoteDisconnected):
            ask(server.url("/silent"))
        for path in ("/chunks", "/short"):
            with pytest.raises(http.client.IncompleteRead):
                ask(server.url(path))


def test_a_mistake_in_the_handler_is_shown():
    with LocalServer(lambda request: 1 / 0) as server:
        answer = ask(server.url())
        assert answer.status == 500 and b"ZeroDivisionError" in answer.body


def test_drop_idle_closes_what_waits():
    with LocalServer(echo) as server:
        connection = http.client.HTTPConnection(server.host, server.port, timeout=5)
        connection.request("GET", "/")
        connection.getresponse().read()
        assert server.open_connections == 1
        assert server.drop_idle() == 1
        assert server.open_connections == 0
        with pytest.raises(ConnectionError):
            connection.request("GET", "/")
            connection.getresponse()
        connection.close()


def test_nothing_is_left_running():
    before = threading.active_count()
    with LocalServer(echo) as server:
        connection = http.client.HTTPConnection(server.host, server.port, timeout=5)
        connection.request("GET", "/")
        connection.getresponse().read()
    connection.close()
    for thread in threading.enumerate():
        if "process_request" in thread.name:
            thread.join(5)
    assert threading.active_count() == before
    with pytest.raises(OSError):
        ask(server.url(), timeout=0.5)
