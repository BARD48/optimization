import os
import select
import socket
import ssl
import struct

import pytest

from velopt.io.peer_gone import answer_waiting, peer_closed
from velopt.io.peer_gone.baseline import answer_all


@pytest.fixture
def pair():
    """A client and a server socket, connected over TCP."""
    with socket.create_server(("127.0.0.1", 0)) as listener:
        client = socket.create_connection(listener.getsockname(), timeout=5)
        server, _ = listener.accept()
    with client, server:
        yield client, server


def arrived(server):
    """Wait until what the client did has reached the other side."""
    assert select.select([server], [], [], 5)[0]


@pytest.mark.parametrize("timeout", [None, 0, 5])
def test_quiet_then_closed(pair, timeout):
    client, server = pair
    server.settimeout(timeout)
    assert not peer_closed(server)
    client.close()
    arrived(server)
    assert peer_closed(server) and peer_closed(server)
    assert server.gettimeout() == timeout


def test_waiting_data_is_left_in_place_and_counts_as_there(pair):
    client, server = pair
    client.sendall(b"request")
    arrived(server)
    assert not peer_closed(server) and not peer_closed(server)
    client.close()
    assert not peer_closed(server)  # in doubt it is served
    assert server.recv(100) == b"request"
    arrived(server)
    assert peer_closed(server)


def test_a_reset_connection(pair):
    client, server = pair
    at_once = struct.pack("hh" if os.name == "nt" else "ii", 1, 0)
    client.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, at_once)
    client.close()
    arrived(server)
    assert peer_closed(server) and peer_closed(server)


def test_a_client_that_only_stopped_sending_looks_gone(pair):
    client, server = pair
    client.shutdown(socket.SHUT_WR)
    arrived(server)
    assert peer_closed(server)


def test_a_socket_closed_here(pair):
    _, server = pair
    server.close()
    assert peer_closed(server)


def test_a_socket_without_a_connection_is_in_doubt():
    with socket.socket() as alone:
        assert not peer_closed(alone)


def test_a_tls_socket(pair):
    client, server = pair
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    with context.wrap_socket(server, server_side=True, do_handshake_on_connect=False) as secure:
        with pytest.raises(ValueError, match="flags"):
            secure.recv(1, socket.MSG_PEEK)
        assert not peer_closed(secure)
        client.close()
        arrived(secure)
        assert peer_closed(secure)


def test_the_look_happens_when_the_turn_comes():
    pairs = [socket.socketpair() for _ in range(4)]
    waiting = [(server, number) for number, (_, server) in enumerate(pairs)]
    worked = []

    def work(number):
        worked.append(number)
        if number == 1:  # the next client loses patience meanwhile
            pairs[2][0].close()
            arrived(pairs[2][1])
        return number * 10

    try:
        pairs[0][0].close()
        arrived(pairs[0][1])
        answers = list(answer_waiting(waiting, work))
        assert worked == [1, 3]
        assert answers == [(pairs[1][1], 10), (pairs[3][1], 30)]
        assert [answer for _, answer in answer_all(waiting, work)] == [0, 10, 20, 30]
    finally:
        for client, server in pairs:
            client.close()
            server.close()
