import threading

import pytest

from velopt.caching.capability_probe import CapabilityMemory
from velopt.caching.capability_probe.baseline import TryEachTime


class Refused(Exception):
    pass


class Network:
    """Servers, the options they know, and the requests they got."""

    def __init__(self, **servers):
        self.servers = servers
        self.sent = []
        self.now = 0.0
        self.error = None

    def request(self, server, option=None):
        self.sent.append((server, option))
        if self.error:
            raise self.error
        if option is not None and option not in self.servers[server]:
            raise Refused(option)
        return f"{server} ok"

    def memory(self, **options):
        return CapabilityMemory(
            lambda error: isinstance(error, Refused), clock=lambda: self.now, **options
        )

    def ask(self, memory, server, option="zip"):
        return memory.call(
            server, option, lambda: self.request(server, option), lambda: self.request(server)
        )


@pytest.fixture
def network():
    return Network(new={"zip"}, old=set(), older=set())


def test_a_refused_option_is_sent_once(network):
    memory = network.memory()
    assert [network.ask(memory, "old") for _ in range(4)] == ["old ok"] * 4
    assert network.sent == [("old", "zip")] + [("old", None)] * 4
    assert not memory.may_support("old", "zip")


def test_the_usual_way_sends_it_each_time(network):
    memory = TryEachTime(lambda error: isinstance(error, Refused))
    for _ in range(3):
        network.ask(memory, "old")
    assert network.sent == [("old", "zip"), ("old", None)] * 3


def test_a_supported_option_is_always_used(network):
    memory = network.memory()
    for _ in range(3):
        assert network.ask(memory, "new") == "new ok"
    assert network.sent == [("new", "zip")] * 3 and len(memory) == 0


def test_targets_and_options_are_separate(network):
    memory = network.memory()
    network.ask(memory, "old")
    network.sent.clear()
    network.ask(memory, "older")
    network.ask(memory, "new")
    network.ask(memory, "old", "other")
    assert network.sent == [
        ("older", "zip"),
        ("older", None),
        ("new", "zip"),
        ("old", "other"),
        ("old", None),
    ]


@pytest.mark.parametrize("error", [TimeoutError("slow"), PermissionError("who are you")])
def test_an_unrelated_error_teaches_nothing_and_is_not_repeated(network, error):
    memory = network.memory()
    network.error = error
    with pytest.raises(type(error)):
        network.ask(memory, "new")
    assert network.sent == [("new", "zip")] and len(memory) == 0
    network.error = None
    network.ask(memory, "new")
    assert network.sent[-1] == ("new", "zip")


def test_if_the_call_fails_without_the_option_too_nothing_is_learned(network):
    memory = network.memory()
    network.error = Refused("the request itself is wrong")
    for _ in range(2):
        with pytest.raises(Refused, match="itself is wrong"):
            network.ask(memory, "new")
    assert len(memory) == 0
    network.error = None
    assert network.ask(memory, "new") == "new ok"
    assert network.sent == [("new", "zip"), ("new", None)] * 2 + [("new", "zip")]


def test_an_error_without_the_option_does_not_change_what_is_known(network):
    memory = network.memory()
    network.ask(memory, "old")
    network.error = TimeoutError()
    with pytest.raises(TimeoutError):
        network.ask(memory, "old")
    assert not memory.may_support("old", "zip")


def test_after_its_time_the_option_is_tried_again(network):
    memory = network.memory(ttl=10)
    network.ask(memory, "old")
    network.now = 9.9
    network.ask(memory, "old")
    assert network.sent[-1] == ("old", None) and len(network.sent) == 3
    network.now = 10
    network.servers["old"] = {"zip"}  # it was updated
    network.ask(memory, "old")
    assert network.sent[-1] == ("old", "zip") and len(memory) == 0


def test_the_number_of_entries_is_bounded(network):
    memory = network.memory(max_entries=2)
    for target in ("a", "b", "a", "c"):
        memory.learn_unsupported(target, "zip")
    assert len(memory) == 2
    assert [memory.may_support(target, "zip") for target in "abc"] == [False, True, False]


def test_none_is_a_result(network):
    memory = network.memory()
    assert memory.call("t", "o", lambda: None, lambda: "not called") is None


@pytest.mark.parametrize("options", [{"ttl": 0}, {"ttl": float("nan")}, {"max_entries": 0}])
def test_wrong_limits_are_refused(network, options):
    with pytest.raises(ValueError, match="must be"):
        network.memory(**options)


def test_threads(network):
    memory = network.memory()
    start, answers = threading.Barrier(6), []

    def work(server):
        start.wait(5)
        for _ in range(200):
            answers.append(network.ask(memory, server) == f"{server} ok")

    threads = [
        threading.Thread(target=work, args=(server,), daemon=True) for server in ("old", "new") * 3
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(10)
    assert len(answers) == 1200 and all(answers)
    assert network.sent.count(("old", "zip")) <= 3  # at most one per thread
    assert len(memory) == 1
