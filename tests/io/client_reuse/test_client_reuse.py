import http.client
import threading

import pytest

from velopt.bench.servers import Cut, LocalServer, Reply
from velopt.io.client_reuse import ConnectionPool, PoolTimeout, baseline


class Clock:
    now = 1000.0

    def __call__(self):
        return self.now


def path(request):
    return request.path.encode()


def test_same_answers_as_new_connections_over_one():
    with LocalServer(path) as server, ConnectionPool() as pool:
        urls = [server.url(f"/{number}?q={number}") for number in range(20)]
        usual = [baseline.request("GET", url) for url in urls]
        assert server.connections == 20
        server.reset()
        kept = [pool.request("GET", url) for url in urls]
        assert [(a.status, a.body) for a in kept] == [(a.status, a.body) for a in usual]
        assert server.connections == 1


def test_methods_bodies_and_other_statuses():
    def handle(request):
        return Reply(request.method.encode() + request.body, 404, {"X-Seen": "yes"})

    with LocalServer(handle) as server, ConnectionPool() as pool:
        answer = pool.request("post", server.url(), body=b"-data")
        assert (answer.status, answer.body, answer.headers["x-seen"]) == (404, b"POST-data", "yes")
        assert pool.request("HEAD", server.url()).body == b""
        assert pool.request("GET", server.url()).body == b"GET"
        assert server.connections == 1


def test_an_idle_connection_expires():
    clock = Clock()
    with LocalServer(path) as server, ConnectionPool(idle_limit=5, clock=clock) as pool:
        pool.request("GET", server.url())
        clock.now += 4.9
        pool.request("GET", server.url())
        assert server.connections == 1
        clock.now += 5
        pool.request("GET", server.url())
        assert server.connections == 2


def test_connections_are_limited_and_waiting_ends():
    arrived, go = threading.Semaphore(0), threading.Event()

    def slow(request):
        arrived.release()
        assert go.wait(5)
        return path(request)

    with LocalServer(slow) as server, ConnectionPool(per_server=2) as pool:
        bodies = []
        threads = [
            threading.Thread(
                target=lambda n=n: bodies.append(pool.request("GET", server.url(f"/{n}")).body)
            )
            for n in range(6)
        ]
        for thread in threads:
            thread.start()
        assert arrived.acquire(timeout=5) and arrived.acquire(timeout=5)
        assert server.connections == 2
        go.set()
        for thread in threads:
            thread.join(5)
        assert sorted(bodies) == [f"/{n}".encode() for n in range(6)]
        assert server.connections == 2


def test_a_caller_does_not_wait_for_ever():
    arrived, go = threading.Event(), threading.Event()

    def slow(request):
        arrived.set()
        assert go.wait(5)
        return b"late"

    with LocalServer(slow) as server, ConnectionPool(per_server=1) as pool:
        worker = threading.Thread(target=pool.request, args=("GET", server.url()))
        worker.start()
        assert arrived.wait(5)
        pool._timeout = 0.05
        with pytest.raises(PoolTimeout):
            pool.request("GET", server.url())
        go.set()
        worker.join(5)
        assert pool.request("GET", server.url()).body == b"late"
        assert server.connections == 1


@pytest.mark.parametrize("method", ["GET", "PUT", "DELETE"])
def test_a_closed_connection_is_replaced_once(method):
    with LocalServer(path) as server, ConnectionPool() as pool:
        pool.request("GET", server.url())
        server.drop_idle()
        assert pool.request(method, server.url("/again")).body == b"/again"
        assert (server.connections, server.requests) == (2, 2)


def test_a_post_is_not_sent_twice():
    with LocalServer(path) as server, ConnectionPool() as pool:
        pool.request("GET", server.url())
        server.drop_idle()
        with pytest.raises(ConnectionError):
            pool.request("POST", server.url(), body=b"pay")
        assert server.requests == 1
        assert pool.request("POST", server.url(), body=b"pay").status == 200


def test_the_second_failure_is_raised():
    seen = []

    def handle(request):
        seen.append(request.client)
        if len(seen) > 1:
            raise Cut
        return b"first"

    with LocalServer(handle) as server, ConnectionPool() as pool:
        pool.request("GET", server.url())
        with pytest.raises(ConnectionError):
            pool.request("GET", server.url())
        assert len(seen) == 3 and seen[0] == seen[1] != seen[2]
        with pytest.raises(ConnectionError):  # a new connection gets no second chance
            pool.request("GET", server.url())
        assert len(seen) == 4


def test_no_retry_once_a_part_of_the_answer_came():
    def half():
        yield b"half"
        raise Cut

    def handle(request):
        return Reply(half()) if request.path == "/half" else b"whole"

    with LocalServer(handle) as server, ConnectionPool() as pool:
        pool.request("GET", server.url())
        with pytest.raises(http.client.IncompleteRead):
            pool.request("GET", server.url("/half"))
        assert server.requests == 2
        assert pool.request("GET", server.url()).body == b"whole"
        assert server.connections == 2


def test_a_server_that_wants_to_close_is_heard():
    with (
        LocalServer(lambda r: Reply(b"x", headers={"Connection": "close"})) as server,
        ConnectionPool() as pool,
    ):
        for _ in range(3):
            assert pool.request("GET", server.url()).body == b"x"
        assert server.connections == 3


def test_identities_never_share_a_connection():
    used = {}

    def handle(request):
        who = request.headers.get("Authorization") or request.headers.get("Cookie") or "nobody"
        used.setdefault(who, set()).add(request.client)
        return b""

    with LocalServer(handle) as server, ConnectionPool() as pool:
        for _ in range(3):
            pool.request("GET", server.url())
            pool.request("GET", server.url(), headers={"Authorization": "ada"})
            pool.request("GET", server.url(), headers={"authorization": "bob"})
            pool.request("GET", server.url(), headers={"COOKIE": "session=1"})
        assert server.connections == 4
        ports = list(used.values())
        assert all(len(p) == 1 for p in ports) and len(set.union(*ports)) == 4
        assert not any("ada" in part for key in pool._idle for part in map(str, key))


def test_a_named_identity_overrides_the_guess():
    with LocalServer(path) as server, ConnectionPool() as pool:
        for token in ("one", "two"):  # the same user with a renewed token
            pool.request("GET", server.url(), headers={"Authorization": token}, identity="ada")
        assert server.connections == 1
        pool.request("GET", server.url(), identity="bob")
        assert server.connections == 2


def test_closing_leaves_nothing_open():
    with LocalServer(path) as server:
        with ConnectionPool() as pool:
            for name in "abc":
                pool.request("GET", server.url(), identity=name)
            assert server.open_connections == 3
        with server._changed:
            assert server._changed.wait_for(lambda: not server._open, 5)
        with pytest.raises(RuntimeError):
            pool.request("GET", server.url())
        pool.close()


@pytest.mark.parametrize("url", ["ftp://host/", "/path", "http://", "http://user:pw@host/"])
def test_wrong_addresses_are_refused(url):
    with ConnectionPool() as pool, pytest.raises(ValueError):
        pool.request("GET", url)


@pytest.mark.parametrize("options", [{"per_server": 0}, {"idle_limit": -1}, {"timeout": 0}])
def test_wrong_options_are_refused(options):
    with pytest.raises(ValueError):
        ConnectionPool(**options)
