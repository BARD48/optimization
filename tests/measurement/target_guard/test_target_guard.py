import contextlib
import socket
import threading

import pytest

from velopt.bench.servers import LocalServer, Reply
from velopt.measurement.target_guard import (
    DisposableTarget,
    TargetRefused,
    baseline,
    benchmark,
    require_disposable,
)
from velopt.measurement.target_guard.benchmark import MARKER, Network


def never(*_):
    raise AssertionError("this target must be refused before anybody is contacted")


def guard(address, *, ips=("127.0.0.1",), answer=MARKER, **options):
    """The guard in a network where every name leads to ``ips`` and everybody says ``answer``."""
    options.setdefault("resolve", lambda host, port: ips)
    options.setdefault("ask", lambda ip, port: answer)
    return require_disposable(address, marker=MARKER, **options)


def test_a_disposable_target_is_returned_with_its_checked_address():
    target = guard("http://localhost:8080/", ips=("127.0.0.1",))
    assert target == DisposableTarget("http", "localhost", "127.0.0.1", 8080, overridden=False)
    assert target.url == "http://127.0.0.1:8080"
    assert guard("http://[::1]:8080").url == "http://[::1]:8080"


@pytest.mark.parametrize(
    ("address", "port"),
    [("http://localhost", 80), ("https://localhost", 443), ("HTTP://LocalHost:65535", 65535)],
)
def test_ports_and_letters_are_normalised(address, port):
    target = guard(address)
    assert (target.host, target.port) == ("localhost", port)


@pytest.mark.parametrize(
    "address",
    [
        "http://localhost@shop.example",
        "http://localhost:80@shop.example",
        "http://localhost%40shop.example",
        "http://user:secret@127.0.0.1",
        "http://shop.example/?host=localhost",
        "http://shop.example#localhost",
        "http://shop.example/localhost",
        "http://shop.example\\@localhost",
        "http:\\\\localhost",
        "http:/localhost",
        "http:///localhost",
        "//localhost",
        "localhost:80",
        "localhost",
        "",
        " http://localhost",
        "http://localhost\n",
        "http://local\thost",
        "http://localhost\x00.shop.example",
        "http://localhost ",
        "http://localhost,shop.example",
        "http://local%68ost",
        "http://localhost:",
        "http://localhost:0",
        "http://localhost:080",
        "http://localhost:65536",
        "http://localhost:99999999",
        "http://localhost:80:80",
        "http://localhost:-1",
        "http://localhost:8o",
        "ftp://localhost",
        "http://localhost.",
        "http://.localhost",
        "http://local..host",
        "http://-localhost",
        "http://*",
        "http://" + "a" * 64,
        "http://" + "a." * 130 + "b",
        "http://loca\u0142host",
        "http://\u212ahost",  # the Kelvin sign, which becomes a plain k in lower case
        "http://\uff11\uff12\uff17.0.0.1",  # full-width digits
        "http://127\u30020.0.1",  # an ideographic full stop
    ],
)
def test_an_address_that_is_not_plain_is_refused_unasked(address):
    with pytest.raises(TargetRefused):
        guard(address, resolve=never, ask=never)


def test_a_password_in_the_address_does_not_get_into_the_message():
    with pytest.raises(TargetRefused) as caught:
        guard("http://user:secret@127.0.0.1", resolve=never, ask=never)
    assert "secret" not in str(caught.value)


@pytest.mark.parametrize(
    "host",
    [
        "2130706433",
        "127.1",
        "127.0.1",
        "0x7f000001",
        "0x7f.0.0.1",
        "127.0.0.0x1",
        "0177.0.0.1",
        "127.0.0.01",
        "127.0.0.256",
        "127.0.0.1.1",
        "[127.0.0.1]",
        "::1",
        "[::1",
        "[::1%25lo]",
        "[::1%lo]",
        "[:::1]",
        "[1:2:3]",
        "[::1].shop.example",
        "[localhost]",
        "[]",
    ],
)
def test_unusual_spellings_of_numbers_are_refused_unasked(host):
    with pytest.raises(TargetRefused):
        guard(f"http://{host}:80", resolve=never, ask=never)


@pytest.mark.parametrize(
    ("host", "ip"),
    [
        ("127.0.0.1", "127.0.0.1"),
        ("127.8.9.10", "127.8.9.10"),
        ("[::1]", "::1"),
        ("[0:0:0:0:0:0:0:1]", "::1"),
        ("[0000::0001]", "::1"),
        ("[::ffff:127.0.0.1]", "127.0.0.1"),
        ("[::FFFF:7f00:1]", "127.0.0.1"),
    ],
)
def test_loopback_numbers_pass_without_a_lookup(host, ip):
    assert guard(f"http://{host}:80", resolve=never).ip == ip


@pytest.mark.parametrize(
    "host",
    [
        "0.0.0.0",
        "[::]",
        "[::ffff:0.0.0.0]",
        "10.0.0.5",
        "192.168.1.1",
        "169.254.169.254",
        "128.0.0.1",
        "255.255.255.255",
        "224.0.0.1",
        "[::ffff:10.0.0.5]",
        "[::127.0.0.1]",
        "[64:ff9b::7f00:1]",
        "[2002:7f00:1::]",
        "[fe80::1]",
        "[fc00::1]",
        "[2001:db8::1]",
        "[::2]",
    ],
)
def test_other_numbers_are_refused_even_when_they_know_the_marker(host):
    with pytest.raises(TargetRefused):
        guard(f"http://{host}:80", ask=never)


@pytest.mark.parametrize(
    "ips",
    [
        ("203.0.113.7",),
        ("127.0.0.1", "203.0.113.7"),
        ("::1", "127.0.0.1", "10.0.0.1"),
        ("::ffff:10.0.0.1",),
        ("0.0.0.0",),
        ("fe80::1%12",),
        ("not an address",),
        (),
    ],
)
def test_a_name_must_lead_to_loopback_addresses_only(ips):
    with pytest.raises(TargetRefused):
        guard("http://localhost:80", ips=ips, ask=never)


@pytest.mark.parametrize(
    "error", [socket.gaierror("no such name"), TimeoutError(), UnicodeError("label too long")]
)
def test_a_failed_lookup_is_a_refusal(error):
    def broken(host, port):
        raise error

    with pytest.raises(TargetRefused, match="looked up") as caught:
        guard("http://localhost:80", resolve=broken, ask=never)
    assert caught.value.__cause__ is error


@pytest.mark.parametrize(
    "answer",
    ["", "ok", MARKER.upper(), MARKER + "!", "x" + MARKER, f"<p>{MARKER}</p>", MARKER[:-1]],
)
def test_only_the_whole_marker_counts(answer):
    with pytest.raises(TargetRefused, match="marker"):
        guard("http://127.0.0.1:80", answer=answer)


def test_white_space_around_the_marker_is_ignored():
    assert guard("http://127.0.0.1:80", answer=f" {MARKER}\r\n").port == 80


def test_the_address_that_answers_is_the_one_returned():
    asked = []

    def ask(ip, port):
        asked.append((ip, port))
        if ip == "::1":
            raise ConnectionRefusedError
        return MARKER

    ips = ("::1", "::1", "127.0.0.1")
    assert guard("http://localhost:81", ips=ips, ask=ask).ip == "127.0.0.1"
    assert asked == [("::1", 81), ("127.0.0.1", 81)]


def test_a_wrong_answer_on_one_address_is_not_healed_by_the_next():
    answers = {"::1": "another service", "127.0.0.1": MARKER}
    with pytest.raises(TargetRefused):
        guard("http://localhost:81", ips=tuple(answers), ask=lambda ip, port: answers[ip])


def test_nobody_answers():
    def silent(ip, port):
        raise TimeoutError("nothing came back")

    with pytest.raises(TargetRefused, match="nothing came back"):
        guard("http://localhost:81", ips=("::1", "127.0.0.1"), ask=silent)


def test_other_errors_of_ask_stop_the_tool_too():
    with pytest.raises(ZeroDivisionError):
        guard("http://127.0.0.1:81", ask=lambda ip, port: 1 / 0)


def test_a_target_that_does_not_speak_http_needs_its_own_question():
    with pytest.raises(TargetRefused, match="ask"):
        require_disposable("postgresql://127.0.0.1:5432", marker=MARKER)
    assert guard("postgresql://127.0.0.1:5432").scheme == "postgresql"
    with pytest.raises(TargetRefused, match="port"):
        guard("postgresql://127.0.0.1")


def test_the_override_names_one_host_exactly():
    options = {"allow_host": "load-7.test.example", "ips": ("10.0.0.7", "10.0.0.8"), "ask": never}
    target = guard("http://Load-7.test.example:81", **options)
    assert target == DisposableTarget("http", "load-7.test.example", "10.0.0.7", 81, True)
    for host in ("load-70.test.example", "x.load-7.test.example", "load-7.test", "10.0.0.7"):
        with pytest.raises(TargetRefused):
            guard(f"http://{host}:81", **options)


def test_the_override_knows_every_spelling_of_an_ipv6_address():
    target = guard("http://[2001:DB8:0::5]:81", allow_host="2001:db8::5", ask=never)
    assert (target.ip, target.overridden) == ("2001:db8::5", True)


def test_the_override_does_not_excuse_an_odd_address():
    for address in ("http://a@load-7", "http://load-7/?x", "http://load-7:0"):
        with pytest.raises(TargetRefused):
            guard(address, allow_host="load-7", resolve=never, ask=never)
    for ips in ((), ("0.0.0.0",), ("224.0.0.1",)):
        with pytest.raises(TargetRefused):
            guard("http://load-7", allow_host="load-7", ips=ips, ask=never)


@pytest.mark.parametrize(
    "allow", ["", "*", "*.example", "Load-7", "load-7:80", "load-7.", " load-7", "[::1]", "127.1"]
)
def test_an_override_that_is_not_one_plain_host_is_an_error(allow):
    with pytest.raises(ValueError):
        guard("http://127.0.0.1:80", allow_host=allow, resolve=never, ask=never)


@pytest.mark.parametrize(
    "options",
    [
        {"marker": ""},
        {"marker": "ok"},
        {"marker": MARKER + "\n"},
        {"marker": "/.disposable"},
        {"marker": MARKER, "path": "disposable"},
        {"marker": MARKER, "path": "/a b"},
        {"marker": MARKER, "path": "/a\r\nHost: shop.example"},
        {"marker": MARKER, "timeout": 0},
    ],
)
def test_unusable_arguments(options):
    with pytest.raises(ValueError):
        require_disposable("http://127.0.0.1:80", ask=never, resolve=never, **options)


def test_a_refusal_is_a_permission_error():
    assert issubclass(TargetRefused, PermissionError)


def test_a_real_server_passes_whatever_the_proxy_settings_say(monkeypatch):
    for name in ("http_proxy", "HTTP_PROXY", "all_proxy", "ALL_PROXY"):
        monkeypatch.setenv(name, "http://127.0.0.1:1")
    with LocalServer(lambda request: MARKER.encode() + b"\n") as server:
        target = require_disposable(server.url(), marker=MARKER, timeout=10)
        assert (target.ip, target.port) == ("127.0.0.1", server.port)
        assert (server.requests, server.connections) == (1, 1)


def test_the_request_goes_to_the_path_and_does_not_give_the_marker_away():
    seen = []
    with one_reply(b"HTTP/1.1 200 OK\r\n\r\n" + MARKER.encode(), seen) as port:
        require_disposable(f"http://127.0.0.1:{port}", marker=MARKER, path="/lab", timeout=10)
    assert seen[0].startswith(b"GET /lab HTTP/1.0\r\nHost: 127.0.0.1:")
    assert MARKER.encode() not in seen[0]


@contextlib.contextmanager
def one_reply(reply, seen=None, *, piecewise=False):
    """A server that answers one connection with these bytes, one by one if asked to."""
    with socket.create_server(("127.0.0.1", 0)) as listener:
        listener.settimeout(10)

        def serve():
            with contextlib.suppress(OSError):
                connection, _ = listener.accept()
                with connection:
                    connection.settimeout(10)
                    request = connection.recv(4096)
                    if seen is not None:
                        seen.append(request)
                    if not piecewise:
                        connection.sendall(reply)
                        return
                    for _ in range(500):  # until the other side gives up
                        connection.sendall(reply[:1])
                        threading.Event().wait(0.01)

        thread = threading.Thread(target=serve, daemon=True)
        thread.start()
        yield listener.getsockname()[1]
        thread.join(10)
        assert not thread.is_alive()


def refused_by(reply, **options):
    piecewise = options.pop("piecewise", False)
    options = {"timeout": 10} | options
    with one_reply(reply, piecewise=piecewise) as port, pytest.raises(TargetRefused) as caught:
        require_disposable(f"http://127.0.0.1:{port}", marker=MARKER, **options)
    return str(caught.value)


@pytest.mark.parametrize("status", [301, 302, 303, 307, 308])
def test_a_redirect_is_refused_and_not_followed(status):
    with LocalServer(lambda request: MARKER.encode()) as elsewhere:
        there = {"Location": elsewhere.url("/.disposable")}
        with (
            LocalServer(lambda request: Reply(MARKER.encode(), status, there)) as server,
            pytest.raises(TargetRefused, match=str(status)),
        ):
            require_disposable(server.url(), marker=MARKER, timeout=10)
        assert (server.requests, elsewhere.requests) == (1, 0)


@pytest.mark.parametrize(
    "reply",
    [
        b"",
        b"\r\n\r\n" + MARKER.encode(),
        b"HTTP/1.1 404 Not Found\r\n\r\n" + MARKER.encode(),
        b"HTTP/1.1 500\r\n\r\n" + MARKER.encode(),
        b"SSH-2.0 200 OK\r\n\r\n" + MARKER.encode(),
        b"HTTP/1.1 200 OK\r\nX-Marker: " + MARKER.encode() + b"\r\n\r\n",
        b"HTTP/1.1 200 OK\r\n\r\n\xff\xfe",
        b"\x00" * 100,
    ],
)
def test_other_replies_are_refused(reply):
    refused_by(reply)


def test_an_endless_answer_is_cut_off():
    reply = b"HTTP/1.1 200 OK\r\n\r\n" + MARKER.encode() + b" " * 20_000
    assert "more than a marker" in refused_by(reply)


def test_a_dripping_answer_does_not_hold_the_tool():
    # One byte at a time never makes a single read time out, so only the total limit can end this.
    assert "does not answer" in refused_by(b"H", piecewise=True, timeout=0.2)


def test_a_closed_port_is_a_refusal():
    with socket.create_server(("127.0.0.1", 0)) as listener:
        port = listener.getsockname()[1]
    with pytest.raises(TargetRefused, match="does not answer"):
        require_disposable(f"http://127.0.0.1:{port}", marker=MARKER, timeout=0.3)


def test_the_word_check_is_fooled_and_the_guard_is_not():
    plan = benchmark.SUITE.datasets["small"]()
    by_word, guarded = (variant.run(plan) for variant in benchmark.SUITE.variants)
    assert benchmark.agree_on_plain_addresses(by_word, guarded)
    assert benchmark.SUITE.observe(by_word) == {"real_hit": 100, "own_refused": 20}
    assert benchmark.SUITE.observe(guarded) == {"real_hit": 0, "own_refused": 0}
    assert baseline.require_local("http://shop.example", force=True) == "http://shop.example"


def test_the_made_up_network_knows_only_its_names():
    network = Network({}, {})
    with pytest.raises(TargetRefused):
        require_disposable("http://a.example", marker=MARKER, resolve=network.resolve)
