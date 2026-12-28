import contextlib
import socket
import threading
import time

import pytest

from velopt.reliability.hand_back_unread import Balancer, NoReplica, OutcomeUnknown
from velopt.reliability.hand_back_unread.baseline import RoundRobin
from velopt.reliability.hand_back_unread.benchmark import Replica

OK = b"HTTP/1.1 200 OK\r\nContent-Length: 2\r\n\r\nok"
GO_ON = b"HTTP/1.1 100 Continue\r\n\r\n"


class Raw:
    """A server that does exactly what a test tells it, and keeps what it received."""

    def __init__(self, serve):
        self.received, self.calls = [], 0
        self._serve = serve
        self._listener = socket.create_server(("127.0.0.1", 0))
        self._listener.settimeout(0.05)
        self.address = self._listener.getsockname()
        self._ended = threading.Event()
        self._thread = threading.Thread(target=self._run)
        self._thread.start()

    def _run(self):
        while not self._ended.is_set():
            with contextlib.suppress(OSError):
                line, _ = self._listener.accept()
                with line:
                    line.settimeout(5)
                    self.calls += 1
                    self._serve(self, line)

    def headers(self, line):
        data = b""
        while b"\r\n\r\n" not in data:
            data += line.recv(65536)
        self.received.append(data)
        return data

    def close(self):
        self._ended.set()
        self._thread.join(10)
        self._listener.close()
        assert not self._thread.is_alive()


@pytest.fixture
def start():
    running, before = [], set(threading.enumerate())

    def make(kind, *arguments, **options):
        running.append(kind(*arguments, **options))
        return running[-1]

    yield make
    for server in running:
        server.close()
    assert set(threading.enumerate()) <= before


def closed_port():
    with socket.create_server(("127.0.0.1", 0)) as listener:
        return listener.getsockname()


def test_a_refusal_is_not_seen_by_the_client(start):
    good, unready = start(Replica), start(Replica, ready=False)
    addresses = [unready.address, good.address]
    assert RoundRobin(addresses).request("POST", "/", b"x" * 10).status in (502, 503)
    answer = Balancer(addresses).request("POST", "/", b"x" * 10)
    assert (answer.status, answer.attempts, answer.replica) == (200, 2, good.address)
    assert (good.served, unready.served) == (1, 0)


def test_the_body_is_not_sent_to_a_replica_that_refuses(start):
    def refuse(server, line):
        server.headers(line)
        line.sendall(b"HTTP/1.1 503 Busy\r\nX-Request-Unread: 1\r\nContent-Length: 0\r\n\r\n")
        server.received.append(line.recv(65536))  # b"" when the client hangs up

    refusing, good = start(Raw, refuse), start(Replica)
    answer = Balancer([refusing.address, good.address]).request("POST", "/", b"BODY" * 5000)
    assert answer.status == 200
    head, rest = refusing.received
    assert b"Expect: 100-continue" in head and b"BODY" not in head and rest == b""


def test_the_last_choice_answers_even_if_unready(start):
    replicas = [start(Replica, ready=False) for _ in range(3)]
    answer = Balancer([r.address for r in replicas]).request("POST", "/", b"abc")
    assert (answer.status, answer.attempts) == (200, 3)
    assert [r.served for r in replicas] == [0, 0, 1]


def test_an_unready_replica_answers_when_the_last_one_cannot_be_reached(start):
    unready = start(Replica, ready=False)
    answer = Balancer([unready.address, closed_port()], connect_timeout=0.2).request(
        "POST", "/", b"abc"
    )
    assert (answer.status, answer.attempts, unready.served) == (200, 3, 1)


def test_attempts_are_bounded_and_nobody_reached_is_said(start):
    good = start(Replica)
    dead = [closed_port() for _ in range(3)]
    with pytest.raises(NoReplica, match="2 attempts"):
        Balancer([*dead, good.address], attempts=2, connect_timeout=0.2).request(
            "POST", "/", b"abc"
        )
    assert good.served == 0


def after_the_body(server, line):
    server.headers(line)
    line.sendall(GO_ON)
    server.received.append(line.recv(65536))
    # and hang up without an answer


@pytest.mark.parametrize("method", ["POST", "PATCH"])
def test_a_request_under_way_is_never_repeated(start, method):
    broken, good = start(Raw, after_the_body), start(Replica)
    with pytest.raises(OutcomeUnknown, match=method):
        Balancer([broken.address, good.address]).request(method, "/", b"abc")
    assert broken.received[1] == b"abc" and good.served == 0


def test_a_post_without_a_body_is_under_way_with_its_headers(start):
    broken, good = start(Raw, lambda server, line: server.headers(line)), start(Replica)
    with pytest.raises(OutcomeUnknown):
        Balancer([broken.address, good.address]).request("POST", "/")
    assert good.served == 0


def test_a_method_that_may_repeat_goes_to_another_replica(start):
    def answer(server, line):
        server.headers(line)
        line.sendall(GO_ON)
        line.recv(65536)
        line.sendall(OK)

    broken, good = start(Raw, after_the_body), start(Raw, answer)
    result = Balancer([broken.address, good.address]).request("PUT", "/", b"abc")
    assert (result.status, result.body, result.attempts) == (200, b"ok", 2)


def test_lost_before_the_body_was_sent_is_safe_to_repeat(start):
    lost, good = start(Raw, lambda server, line: server.headers(line)), start(Replica)
    answer = Balancer([lost.address, good.address]).request("POST", "/", b"abc")
    assert (answer.status, answer.attempts, good.served) == (200, 2, 1)
    assert b"abc" not in lost.received[0]


def test_an_answer_cut_short_is_not_passed_on(start):
    def cut(server, line):
        server.headers(line)
        line.sendall(b"HTTP/1.1 200 OK\r\nContent-Length: 100\r\n\r\nhalf")

    server = start(Raw, cut)
    with pytest.raises(NoReplica):
        Balancer([server.address]).request("GET", "/")
    with pytest.raises(OutcomeUnknown):
        Balancer([server.address]).request("POST", "/")


@pytest.mark.parametrize("status", [404, 500, 503])
def test_an_ordinary_error_is_the_answer(start, status):
    def fail(server, line):
        server.headers(line)
        line.sendall(b"HTTP/1.1 %d No\r\nContent-Length: 0\r\n\r\n" % status)

    failing, good = start(Raw, fail), start(Replica)
    answer = Balancer([failing.address, good.address]).request("POST", "/", b"abc")
    assert (answer.status, answer.attempts, good.served) == (status, 1, 0)


def test_a_server_that_ignores_expect_gets_the_body_after_the_wait(start):
    def silent(server, line):
        server.headers(line)
        server.received.append(line.recv(65536))
        line.sendall(OK)

    server = start(Raw, silent)
    answer = Balancer([server.address], continue_wait=0.05).request("POST", "/", b"abc")
    assert answer.body == b"ok" and server.received[1] == b"abc"


def test_time_is_bounded_even_against_a_server_that_drips(start):
    def drip(server, line):
        server.headers(line)
        line.sendall(b"HTTP/1.1 200 OK\r\nContent-Length: 100000\r\n\r\n")
        for server.sent in range(500):
            line.sendall(b"x")
            time.sleep(0.01)

    dripping, good = start(Raw, drip), start(Replica)
    with pytest.raises(OutcomeUnknown):
        Balancer([dripping.address, good.address], timeout=0.2).request("POST", "/")
    dripping.close()
    assert dripping.sent < 499 and good.served == 0  # hung up long before the end


def test_only_the_callers_own_headers_are_passed_on(start):
    def answer(server, line):
        server.headers(line)
        line.sendall(OK)

    first, second = start(Raw, answer), start(Raw, answer)
    Balancer([first.address, second.address]).request(
        "GET", "/", headers={"X-Last-Choice": "1", "Connection": "keep-alive", "X-Mine": "yes"}
    )
    head = first.received[0]
    assert b"X-Mine: yes" in head and b"X-Last-Choice" not in head
    assert head.count(b"Connection:") == 1 and b"keep-alive" not in head


def test_requests_without_a_body_and_head_answers(start):
    def answer(server, line):
        server.headers(line)
        line.sendall(b"HTTP/1.1 200 OK\r\nContent-Length: 50\r\n\r\n")

    server = start(Raw, answer)
    result = Balancer([server.address]).request("head", "/")
    assert (result.status, result.body) == (200, b"")
    assert b"Expect" not in server.received[0]


def test_many_threads_all_get_an_answer(start):
    replicas = [start(Replica), start(Replica, ready=False), start(Replica)]
    balancer = Balancer([replica.address for replica in replicas])
    statuses = []

    def work():
        for _ in range(5):
            statuses.append(balancer.request("POST", "/", b"abc").status)

    threads = [threading.Thread(target=work) for _ in range(6)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(20)
        assert not thread.is_alive()
    assert statuses == [200] * 30 and sum(r.served for r in replicas) == 30


@pytest.mark.parametrize(
    ("replicas", "options"),
    [([], {}), ([("h", 1)], {"attempts": 0}), ([("h", 1)], {"timeout": 0})],
)
def test_impossible_settings_are_refused(replicas, options):
    with pytest.raises(ValueError):
        Balancer(replicas, **options)
