import json
import threading

import pytest

from velopt.bench.servers import LocalServer, Reply
from velopt.reliability.accept_then_deliver import (
    AcceptDesk,
    BadDelivery,
    KeyMismatch,
    allow_list,
    sign_delivery,
    verify_delivery,
)
from velopt.reliability.accept_then_deliver.baseline import hold_open

SECRET = b"0123456789abcdef"
URL = "https://client.example/hook"


class Clock:
    now = 1000.0

    def __call__(self):
        return self.now


class Sender:
    def __init__(self, *statuses):
        self.statuses, self.sent = list(statuses), []

    def __call__(self, url, headers, body, timeout):
        self.sent.append((headers, body))
        status = self.statuses.pop(0) if self.statuses else 200
        if isinstance(status, Exception):
            raise status
        return status


def desk(tmp_path, send=None, clock=None, **options):
    options.setdefault("allowed", allow_list(["https://client.example"]))
    return AcceptDesk(
        tmp_path / "d.db",
        secret=SECRET,
        send=send or Sender(),
        clock=clock or Clock(),
        **options,
    )


def test_the_same_key_gives_the_same_id_and_one_run(tmp_path):
    ran = []
    with desk(tmp_path) as d:
        first = d.accept("a", "k", {"x": 1, "y": 2}, URL)
        again = d.accept("a", "k", {"y": 2, "x": 1}, URL)
        other = d.accept("b", "k", {"x": 1, "y": 2}, URL)
        assert first.call_id == again.call_id != other.call_id
        assert (first.repeated, again.repeated) == (False, True)
        with pytest.raises(KeyMismatch):
            d.accept("a", "k", {"x": 3}, URL)
        while d.work_one(ran.append):
            pass
        with pytest.raises(KeyError):
            d.fetch("b", first.call_id)
    assert len(ran) == 2


def test_the_result_is_stored_before_the_first_delivery(tmp_path):
    seen = []

    def send(url, headers, body, timeout):
        seen.append(d.fetch("a", headers["X-Call-Id"]))
        return 200

    with desk(tmp_path, send) as d:
        d.accept("a", "k", 2, URL)
        call = d.work_one(lambda x: x * 3)
        assert d.fetch("a", call).delivery == "delivered"
    assert (seen[0].state, seen[0].result) == ("done", 6)


def test_retries_with_pauses_then_undelivered_and_fetchable(tmp_path):
    clock, send = Clock(), Sender(500, ConnectionError(), 302)
    with desk(tmp_path, send, clock, max_deliveries=3, backoff=10) as d:
        d.accept("a", "k", 1, URL)
        call = d.work_one(lambda x: x)
        assert d.deliver_due() == 0
        for pause in (10, 20):
            clock.now += pause
            assert d.deliver_due() == 1
        clock.now += 1000
        assert d.deliver_due() == 0
        view = d.fetch("a", call)
    assert (view.delivery, view.deliveries, view.result) == ("undelivered", 3, 1)
    assert len(send.sent) == 3


def test_a_failing_work_is_delivered_as_failed(tmp_path):
    send = Sender()
    with desk(tmp_path, send) as d:
        d.accept("a", "k", 0, URL)
        d.work_one(lambda x: 1 / x)
    assert json.loads(send.sent[0][1])["state"] == "failed"


def test_the_running_limit_holds_across_threads(tmp_path):
    release, inside = threading.Event(), threading.Semaphore(0)
    running, peak, lock = [0], [0], threading.Lock()

    def work(_):
        with lock:
            running[0] += 1
            peak[0] = max(peak[0], running[0])
        inside.release()
        release.wait(5)
        with lock:
            running[0] -= 1

    with desk(tmp_path, running_limit=2) as d:
        for n in range(4):
            d.accept("a", str(n), n, URL)
        threads = [threading.Thread(target=d.work_one, args=(work,)) for _ in range(2)]
        for thread in threads:
            thread.start()
        assert inside.acquire(timeout=5) and inside.acquire(timeout=5)
        assert d.work_one(work) is None
        release.set()
        for thread in threads:
            thread.join(5)
        assert d.work_one(work) is not None
    assert peak[0] == 2


def test_a_lost_worker_gives_the_call_back_a_bounded_number_of_times(tmp_path):
    clock, send = Clock(), Sender()
    with desk(tmp_path, send, clock, lease=10, max_runs=2) as d:
        call = d.accept("a", "k", 1, URL).call_id
        for _ in range(2):
            assert d._claim() is not None  # and the worker dies
            clock.now += 11
        assert d.work_one(lambda x: x) is None
        assert d.fetch("a", call).state == "failed"
        assert d.deliver_due() == 1


def test_an_interrupted_work_goes_back_to_the_queue(tmp_path):
    def stop(_):
        raise KeyboardInterrupt

    with desk(tmp_path, max_runs=1) as d:
        call = d.accept("a", "k", 1, URL).call_id
        with pytest.raises(KeyboardInterrupt):
            d.work_one(stop)
        assert d.work_one(lambda x: x) == call


def test_signatures(tmp_path):
    body = b'{"a":1}'
    headers = {
        "x-call-id": "c",
        "x-timestamp": "1000",
        "x-signature": sign_delivery(SECRET, "c", 1000, body),
    }
    assert verify_delivery(SECRET, headers, body, clock=lambda: 1100) == "c"
    for broken, payload, now, secret in [
        (headers, body + b" ", 1000, SECRET),
        ({**headers, "x-call-id": "d"}, body, 1000, SECRET),
        ({**headers, "x-timestamp": "1001"}, body, 1000, SECRET),
        (headers, body, 1301, SECRET),
        (headers, body, 699, SECRET),
        (headers, body, 1000, b"another secret!!"),
        ({}, body, 1000, SECRET),
    ]:
        with pytest.raises(BadDelivery):
            verify_delivery(secret, broken, payload, clock=lambda now=now: now)


def test_addresses_are_refused_by_default(tmp_path):
    with AcceptDesk(tmp_path / "x.db", secret=SECRET) as d, pytest.raises(ValueError):
        d.accept("a", "k", 1, URL)
    allowed = allow_list(["https://client.example"])
    assert allowed("https://client.example:443/x?y")
    for url in [
        "http://client.example/",
        "https://client.example:444/",
        "https://client.example.evil/",
        "https://user@client.example/",
        "file:///etc",
        "https://[bad",
    ]:
        assert not allowed(url)
    with pytest.raises(ValueError):
        allow_list(["client.example"])
    with pytest.raises(ValueError):
        AcceptDesk(tmp_path / "y.db", secret=b"short")


def test_delivery_over_http(tmp_path):
    got = []

    def handle(request):
        got.append(verify_delivery(SECRET, request.headers, request.body))
        return Reply(status=204)

    with (
        LocalServer(handle) as server,
        AcceptDesk(tmp_path / "h.db", secret=SECRET, allowed=lambda url: True) as d,
    ):
        call = d.accept("a", "k", 1, server.url("/hook")).call_id
        d.work_one(lambda x: x)
        assert d.fetch("a", call).delivery == "delivered"
    assert got == [call]


def test_the_baseline_repeats_the_work():
    ran = []
    slow = hold_open(ran.append, 1, seconds=20, patience=10)
    quick = hold_open(lambda x: x, 7, seconds=1, patience=10)
    assert (slow.result, slow.works, len(ran), quick.result, quick.works) == (None, 3, 3, 7, 1)
