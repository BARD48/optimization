import threading

import pytest

from velopt.caching.process_on_first_need import ItemState, OnNeed, baseline


class Processor:
    """Holds the work back while ``gate`` is closed, and fails as often as asked."""

    def __init__(self):
        self.gate = threading.Event()
        self.gate.set()
        self.started = threading.Event()
        self.runs = []
        self.fail = 0

    def __call__(self, item, description):
        self.runs.append(item)
        self.started.set()
        assert self.gate.wait(5)
        if self.fail:
            self.fail -= 1
            raise OSError("bad")
        return description.upper()


def make(**options):
    work = Processor()
    store = OnNeed(work, **options)
    for number, name in enumerate(["a", "b", "c"]):
        store.discover(number, name)
    return work, store


def test_nothing_is_processed_until_asked_and_then_as_the_baseline_does():
    work, store = make()
    assert {view.state for view in store.listing()} == {ItemState.DISCOVERED}
    assert work.runs == []
    views = store.get([1, 1, 99], max_wait=5)
    usual = baseline.ProcessAll(lambda i, d: d.upper())
    usual.discover(1, "b")
    assert [(v.item, v.result, v.state) for v in views] == [
        (v.item, v.result, v.state) for v in usual.get([1, 1, 99])
    ]
    assert work.runs == [1]
    store.get([1], max_wait=5)
    assert work.runs == [1]
    store.close()


def test_work_goes_on_after_the_wait_and_runs_once_for_all_callers():
    work, store = make()
    work.gate.clear()
    first = store.get([0], max_wait=0)[0]
    assert (first.state, first.result) == (ItemState.QUEUED, None)
    assert work.started.wait(5)
    answers = []
    threads = [
        threading.Thread(target=lambda: answers.extend(store.get([0], max_wait=5)))
        for _ in range(4)
    ]
    for thread in threads:
        thread.start()
    work.gate.set()
    for thread in threads:
        thread.join(5)
    assert [view.result for view in answers] == ["A"] * 4
    assert work.runs == [0]
    store.close()


def test_one_request_starts_a_bounded_number_of_runs():
    work, store = make()
    views = store.get([0, 1, 2], max_items=2, max_wait=5)
    assert [v.state for v in views] == [ItemState.READY, ItemState.READY, ItemState.DISCOVERED]
    assert sorted(work.runs) == [0, 1]
    store.close()


def test_a_failed_item_is_retried_only_after_a_pause():
    now = [0.0]
    work, store = make(retry_after=30, clock=lambda: now[0])
    work.fail = 1
    view = store.get([0], max_wait=5)[0]
    assert (view.state, view.error, view.result) == (ItemState.FAILED, "OSError: bad", None)
    assert store.get([0], max_wait=5)[0].state is ItemState.FAILED
    now[0] = 30
    assert store.get([0], max_wait=5)[0].result == "A"
    assert work.runs == [0, 0]
    store.close()


def test_a_changed_description_forgets_the_old_result():
    _work, store = make()
    store.get([0], max_wait=5)
    store.discover(0, "a")
    assert store.listing()[0].state is ItemState.READY
    store.discover(0, "new")
    assert store.listing()[0].state is ItemState.DISCOVERED
    assert store.get([0], max_wait=5)[0].result == "NEW"
    store.close()


def test_a_refused_item_shows_neither_description_nor_result():
    work, store = make(allowed=lambda user, item, description: user == "ann" or item != 1)
    assert [v.item for v in store.listing("bob")] == [0, 2]
    assert store.get([1], user="bob") == []
    assert work.runs == []
    assert store.get([1], user="ann", max_wait=5)[0].result == "B"
    assert store.get([1], user="bob") == []
    store.close()


def test_closing_without_waiting_puts_unstarted_work_back():
    work, store = make(workers=1)
    work.gate.clear()
    store.get([0, 1], max_wait=0)
    assert work.started.wait(5)
    threading.Timer(0.05, work.gate.set).start()
    store.close(wait_for_work=False)
    states = [v.state for v in store.listing()]
    assert states[:2] == [ItemState.READY, ItemState.DISCOVERED]


@pytest.mark.parametrize("options", [{"workers": 0}, {"retry_after": -1}])
def test_wrong_arguments(options):
    with pytest.raises(ValueError):
        OnNeed(str, **options)
    store = OnNeed(str)
    with pytest.raises(ValueError):
        store.get([], max_wait=-1)
    store.close()
