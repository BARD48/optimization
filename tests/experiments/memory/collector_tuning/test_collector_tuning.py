import gc
import weakref

import pytest

from experiments.memory.collector_tuning import tuned_collector
from experiments.memory.collector_tuning.baseline import default_collector


@pytest.fixture(autouse=True)
def settings():
    """Known settings before each test, and the real ones back afterwards."""
    before, enabled = gc.get_threshold(), gc.isenabled()
    gc.set_threshold(500, 9, *before[2:])
    yield
    gc.set_threshold(*before)
    (gc.enable if enabled else gc.disable)()


def collections():
    return sum(generation["collections"] for generation in gc.get_stats())


@pytest.mark.parametrize("freeze", [True, False])
def test_the_settings_hold_in_the_block_and_are_restored(freeze):
    before = gc.get_threshold()
    with tuned_collector(12_345, freeze=freeze):
        assert gc.get_threshold() == (12_345, *before[1:])
        assert gc.isenabled()
    assert gc.get_threshold() == before


@pytest.mark.parametrize("freeze", [True, False])
def test_they_are_restored_after_an_error(freeze):
    before = gc.get_threshold()
    with pytest.raises(KeyError), tuned_collector(0, freeze=freeze):
        raise KeyError("building failed")
    assert gc.get_threshold() == before
    if freeze:
        assert gc.get_freeze_count() == 0


def test_blocks_can_be_nested():
    before = gc.get_threshold()
    with tuned_collector(1000):
        with tuned_collector(2000):
            assert gc.get_threshold()[0] == 2000
        assert gc.get_threshold()[0] == 1000
    assert gc.get_threshold() == before


def test_a_disabled_collector_stays_disabled():
    gc.disable()
    with tuned_collector():
        assert not gc.isenabled()
    assert not gc.isenabled()


def test_the_result_is_the_same_with_fewer_collections():
    def build():
        return [{"numbers": [n]} for n in range(20_000)]

    tables, counts = [], []
    for block in (default_collector(), tuned_collector(), tuned_collector(0)):
        with block:
            start = collections()
            tables.append(build())
            counts.append(collections() - start)
    assert tables[0] == tables[1] == tables[2]
    assert counts[0] > counts[1] >= counts[2] == 0


class Node:
    pass


def make_cycle():
    node = Node()
    node.itself = node
    return weakref.ref(node)


@pytest.mark.parametrize("freeze", [True, False])
def test_garbage_from_before_and_from_the_block_is_still_found(freeze):
    older = make_cycle()
    with tuned_collector(0, freeze=freeze):
        newer = make_cycle()
        assert newer() is not None
    gc.collect()
    assert older() is None and newer() is None


def test_what_was_frozen_is_out_of_sight_until_the_end():
    older = make_cycle()
    with tuned_collector(0, freeze=True):
        gc.collect()
        assert older() is not None
    gc.collect()
    assert older() is None


def test_a_negative_threshold_is_refused_and_changes_nothing():
    before = gc.get_threshold()
    with pytest.raises(ValueError, match="threshold"), tuned_collector(-1):
        raise AssertionError("not reached")
    assert gc.get_threshold() == before
