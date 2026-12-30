import collections
import socket
import threading
import time
from http.client import HTTPConnection

import pytest

from velopt.reliability.drain_without_reuse import (
    AllRefused,
    DrainingHandler,
    DrainingServer,
    ReplicaClient,
    SentButUnanswered,
)
from velopt.reliability.drain_without_reuse.optimized import _is_open

SOON = 5  # seconds; nothing here waits longer
QUICK = {"announce": 0.05, "linger": 0.5, "limit": SOON}


class Site:
    """Servers that count what they run. ``/wait`` answers only after ``go`` is set."""

    def __init__(self):
        self.runs = collections.Counter()
        self.go, self.inside = threading.Event(), threading.Semaphore(0)
        self.servers, self.clients, self.log = [], [], []

    def server(self, start=True, stalls_for=30.0):
        site = self

        class Handler(DrainingHandler):
            timeout = stalls_for

            def do_GET(self):
                self.answer(self.path)

            def do_POST(self):
                self.answer(self.rfile.read(int(self.headers["Content-Length"])).decode())

            def answer(self, what):
                site.runs[what] += 1
                if self.path == "/wait":
                    site.inside.release()
                    site.go.wait(SOON)
                if self.path == "/late":  # its headers are gone before the drain starts
                    self.send_response(200)
                    site.inside.release()
                    site.go.wait(SOON)
                else:
                    self.send_response(200)
                self.send_header("Content-Length", str(len(what)))
                self.end_headers()
                self.wfile.write(what.encode())

            def log_message(self, format, *args):
                site.log.append(format % args)

        self.servers.append(DrainingServer(("127.0.0.1", 0), Handler))
        return self.servers[-1].start() if start else self.servers[-1]

    def client(self, *servers, **options):
        options = {"max_idle": 0.1, "connect_timeout": 0.3, "timeout": SOON, **options}
        addresses = [getattr(server, "server_address", server) for server in servers]
        self.clients.append(ReplicaClient(addresses, **options))
        return self.clients[-1]


@pytest.fixture
def site():
    site = Site()
    yield site
    site.go.set()
    for client in site.clients:
        client.close()
    for server in site.servers:
        server.drain(announce=0, linger=0, limit=SOON)


def in_thread(function, *args, **options):
    results = []

    def work():
        try:
            results.append(function(*args, **options))
        except Exception as error:
            results.append(error)

    thread = threading.Thread(target=work, daemon=True)
    thread.start()

    def result():
        thread.join(SOON)
        assert not thread.is_alive()
        return results[0]

    return result


def until(condition):
    end = time.monotonic() + SOON
    while not condition():
        assert time.monotonic() < end, "it did not happen in time"
        time.sleep(0.001)


def closed_port():
    with socket.create_server(("127.0.0.1", 0)) as server:
        return server.getsockname()


def test_no_request_is_lost_or_run_twice(site):
    first, second = site.server(), site.server()
    client = site.client(first, second)
    replies, lock = {}, threading.Lock()

    def work(number):
        for order in range(40):
            name = f"{number}/{order}"
            reply = client.request("POST", "/", name.encode())
            with lock:
                replies[name] = reply

    workers = [in_thread(work, number) for number in range(8)]
    until(lambda: len(replies) >= 60)
    report = first.drain(**QUICK)
    assert [worker() for worker in workers] == [None] * 8
    assert len(replies) == 320 and all(name.encode() == r.body for name, r in replies.items())
    assert set(site.runs.values()) == {1} and len(site.runs) == 320
    assert report.cut == 0
    assert {reply.replica for reply in replies.values()} == {
        first.server_address,
        second.server_address,
    }
    before = site.runs.total()
    replies = [client.request("GET", f"/{number}") for number in range(5)]
    assert {reply.replica for reply in replies} == {second.server_address}
    assert site.runs.total() == before + 5


def test_a_request_in_flight_is_finished(site):
    server = site.server()
    reply = in_thread(site.client(server).request, "GET", "/wait")
    assert site.inside.acquire(timeout=SOON)
    drained = in_thread(server.drain, announce=0, linger=0, limit=SOON)
    until(lambda: server.draining)
    site.go.set()
    assert reply().body == b"/wait" and reply().headers["Connection"] == "close"
    assert drained().cut == 0


def test_the_limit_cuts_what_does_not_end(site):
    server = site.server()
    reply = in_thread(site.client(server).request, "POST", "/wait", b"order")
    assert site.inside.acquire(timeout=SOON)
    started = time.monotonic()
    report = server.drain(announce=0, linger=0.05, limit=0.2)
    assert (report.closed_idle, report.cut) == (0, 1)
    assert 0.15 < time.monotonic() - started < 5
    assert isinstance(reply(), SentButUnanswered)
    assert server.drain() is report


def test_an_idle_connection_is_answered_until_the_linger_ends(site):
    server = site.server()
    used, unused = (HTTPConnection(*server.server_address, timeout=SOON) for _ in range(2))
    for connection in (used, unused):
        connection.request("GET", "/first")
        response = connection.getresponse()
        assert response.read() == b"/first" and not response.will_close
    started = time.monotonic()
    drained = in_thread(server.drain, announce=0, linger=0.7, limit=SOON)
    until(lambda: server.socket.fileno() == -1)  # the listener is closed
    used.request("GET", "/second")
    response = used.getresponse()
    assert response.read() == b"/second" and response.headers["Connection"] == "close"
    assert unused.sock.recv(1) == b""
    assert (drained().closed_idle, drained().cut) == (1, 0)
    assert 0.6 < time.monotonic() - started < SOON  # it does not wait for the client to close
    with pytest.raises(OSError):
        socket.create_connection(server.server_address, timeout=0.3)
    used.close()
    unused.close()


def test_a_connection_lingers_from_the_end_of_its_last_answer(site):
    server = site.server()
    connection = HTTPConnection(*server.server_address, timeout=SOON)
    connection.request("GET", "/late")
    assert site.inside.acquire(timeout=SOON)
    drained = in_thread(server.drain, announce=0, linger=0.5, limit=SOON)
    time.sleep(0.55)  # longer than the linger, counted from the start of the drain
    site.go.set()
    response = connection.getresponse()
    assert response.read() == b"/late" and response.headers["Connection"] is None
    connection.request("GET", "/next")
    response = connection.getresponse()
    assert response.read() == b"/next" and response.will_close
    assert drained().cut == 0


def test_whoever_is_connected_before_the_listener_closes_is_served(site):
    server = site.server(start=False)
    connections = [HTTPConnection(*server.server_address, timeout=SOON) for _ in range(5)]
    for number, connection in enumerate(connections):
        connection.request("GET", f"/{number}")
    report = server.drain(**QUICK)
    for number, connection in enumerate(connections):
        response = connection.getresponse()
        assert response.read() == f"/{number}".encode() and response.will_close
    assert report.cut == 0


def test_the_goodbye_is_in_the_answer_and_not_before_it(site):
    server = site.server()
    drained = in_thread(server.drain, announce=0.3, linger=0.3, limit=SOON)
    until(lambda: server.draining)
    with socket.create_connection(server.server_address, timeout=SOON) as raw:
        raw.sendall(
            b"POST / HTTP/1.1\r\nHost: x\r\nContent-Length: 2\r\nExpect: 100-continue\r\n\r\nhi"
        )
        text = b""
        while more := raw.recv(1000):
            text += more
    head, _, rest = text.partition(b"\r\n\r\n")
    assert head == b"HTTP/1.1 100 Continue"
    assert rest.count(b"Connection: close") == 1 and rest.endswith(b"hi")
    drained()


def test_a_refused_connect_goes_to_the_next_server(site):
    dead, server = closed_port(), site.server()
    client = site.client(dead, server)
    assert client.request("GET", "/a").replica == server.server_address
    started = time.monotonic()
    for _ in range(20):  # the dead one is not asked again for now
        assert client.request("GET", "/b").replica == server.server_address
    assert time.monotonic() - started < 5
    with pytest.raises(AllRefused, match=r"127\.0\.0\.1"):
        site.client(dead).request("GET", "/")
    assert site.runs == {"/a": 1, "/b": 20}


def test_a_replica_to_be_avoided_is_still_asked_when_there_is_no_other(site):
    server = site.server()
    client = site.client(server)
    client._avoid(server.server_address)
    assert client.request("GET", "/a").body == b"/a"


def test_what_was_sent_is_never_sent_again():
    """A server that takes the request and closes without a word."""
    seen = []
    with socket.create_server(("127.0.0.1", 0)) as listener:
        listener.settimeout(SOON)

        def serve():
            connection, _ = listener.accept()
            seen.append(connection.recv(1000))
            connection.close()

        served = in_thread(serve)
        client = ReplicaClient([listener.getsockname(), closed_port()], timeout=SOON)
        with pytest.raises(SentButUnanswered, match="POST /pay"):
            client.request("POST", "/pay")
        assert served() is None and len(seen) == 1


def test_connections_are_kept_but_not_for_long(site):
    server = site.server()
    opened = []
    accept = server.process_request
    server.process_request = lambda *args: (opened.append(1), accept(*args))
    client = site.client(server, max_idle=0.3)
    for _ in range(5):
        client.request("GET", "/a")
    assert len(opened) == 1
    time.sleep(0.35)
    client.request("GET", "/a")
    assert len(opened) == 2


def test_a_connection_that_the_server_closed_is_noticed(site):
    server = site.server()
    client = site.client(server, max_idle=60)
    client.request("GET", "/a")
    with server._changed:
        for connection in list(server._since):
            server._shut_down(connection)
    ((_, connection),) = client._kept[server.server_address]
    until(lambda: not _is_open(connection.sock))
    assert client.request("GET", "/b").body == b"/b"


@pytest.mark.parametrize("pause", [0, 0.001, 0.05])
def test_the_thread_of_a_connection_that_is_shut_ends(site, pause):
    """While the client does nothing, and wherever the thread is at that moment."""
    server = site.server()
    site.client(server, max_idle=60).request("GET", "/a")
    time.sleep(pause)
    with server._changed:
        for connection in list(server._since):
            server._shut_down(connection)
    until(lambda: not server._since)


def test_two_requests_that_come_together_are_both_answered(site):
    server = site.server()
    with socket.create_connection(server.server_address, timeout=SOON) as raw:
        request = "GET /{} HTTP/1.1\r\nHost: x\r\n{}\r\n"
        both = request.format("one", "") + request.format("two", "Connection: close\r\n")
        raw.sendall(both.encode())
        text = b""
        while more := raw.recv(1000):
            text += more
    assert text.count(b"200 OK") == 2 and text.index(b"/one") < text.index(b"/two")


def test_half_a_request_does_not_hold_its_thread_for_ever(site):
    server = site.server(stalls_for=0.1)
    with socket.create_connection(server.server_address, timeout=SOON) as raw:
        raw.sendall(b"GET /on")
        assert raw.recv(1) == b""
        until(lambda: not server._since)
    assert site.runs == {} and "timed out" in site.log[0]


def test_wrong_arguments(site):
    with pytest.raises(ValueError, match="linger"):
        site.server().drain(announce=2, linger=1)
    with pytest.raises(ValueError, match="one server"):
        ReplicaClient([])
