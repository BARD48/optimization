import pytest

from velopt.bench.servers import Cut, LocalServer, Reply
from velopt.io.idle_before_peer import IdleLimit, SteadyConnection, announced_timeout
from velopt.io.idle_before_peer.baseline import HopefulConnection
from velopt.io.idle_before_peer.benchmark import Clock, talk


@pytest.mark.parametrize(
    ("header", "seconds"),
    [
        ("timeout=5", 5),
        ("timeout=5, max=1000", 5),
        ("max=1000, Timeout = 75", 75),
        ('timeout="30"', 30),
        ("timeout=0", 0),
        (None, None),
        ("", None),
        ("max=100", None),
        ("timeout=soon", None),
        ("mytimeout=9", None),
        ("timeout=-3", None),
    ],
)
def test_reading_the_header(header, seconds):
    assert announced_timeout(header) == seconds


def test_the_limit_stays_below_the_announced_time():
    limit = IdleLimit(default=4, margin=1)
    assert limit.allows(3.999) and not limit.allows(4)
    for announced, expected in ((75, 74), (5, 4), (2, 1), (1, 0.5), (0, 0)):
        limit.learn(f"timeout={announced}")
        assert limit.seconds == expected
        assert not limit.allows(announced)
        assert not limit.allows(expected)
    limit.learn("timeout=10")
    limit.learn(None)
    limit.learn("max=3")
    assert limit.seconds == 9


def server(seconds=5):
    return LocalServer(
        lambda request: Reply(
            request.body or request.path.encode(), headers={"Keep-Alive": f"timeout={seconds}"}
        )
    )


PAUSES = [0, 1, 4.5, 5, 5.5, 0, 3.9, 60, 0.1]


def test_no_request_meets_a_closed_connection():
    with server() as local:
        clock = Clock()
        hopeful = HopefulConnection(local.host, local.port, clock=clock)
        expected = talk(local, PAUSES, hopeful, clock)
        hopeful.close()
        assert hopeful.errors == 2
        clock = Clock()
        with SteadyConnection(local.host, local.port, clock=clock) as steady:
            assert talk(local, PAUSES, steady, clock) == expected
            assert steady.opened == 5
            local.reset()
            clock.now += 3.9
            assert steady.request("POST", "/", b"body") == (200, b"body")
            assert local.connections == 0


def test_a_shorter_announcement_is_heeded_at_once():
    with server(2) as local:
        clock = Clock()
        with SteadyConnection(
            local.host, local.port, limit=IdleLimit(default=100), clock=clock
        ) as steady:
            steady.request("GET", "/")
            clock.now += 1.5
            steady.request("GET", "/")
            assert steady.opened == 2


def test_a_failure_is_raised_and_not_repeated():
    answers = [b"fine"]

    def handle(request):
        if not answers:
            raise Cut
        return answers.pop()

    with LocalServer(handle) as local, SteadyConnection(local.host, local.port) as steady:
        assert steady.request("GET", "/") == (200, b"fine")
        with pytest.raises(ConnectionError):
            steady.request("GET", "/")
        assert local.requests == 2
        answers.append(b"again")
        assert steady.request("GET", "/") == (200, b"again")
        assert steady.opened == 2


def test_a_server_that_closes_after_each_answer():
    with (
        LocalServer(lambda r: Reply(b"x", headers={"Connection": "close"})) as local,
        SteadyConnection(local.host, local.port) as steady,
    ):
        assert [steady.request("GET", "/") for _ in range(3)] == [(200, b"x")] * 3
        assert steady.opened == 3


@pytest.mark.parametrize("arguments", [(-1, 1), (1, -1)])
def test_wrong_arguments(arguments):
    with pytest.raises(ValueError):
        IdleLimit(*arguments)
