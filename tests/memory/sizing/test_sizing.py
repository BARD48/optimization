import random

import pytest

from velopt.memory.sizing import (
    GIB,
    KIB,
    MIB,
    baseline,
    container_budget,
    graph_index_bytes,
    heap_target,
    page_table_bytes,
    pages_for_shared_buffer,
    split_cache,
)


def test_units():
    assert (KIB, MIB, GIB) == (1024, 1024**2, 1024**3)


def test_budget_by_hand():
    assert container_budget(100 * MIB, 50 * MIB, 4, headroom=0) == 300 * MIB
    assert container_budget(100 * MIB, 50 * MIB, 4, headroom=0.5) == 450 * MIB
    assert container_budget(100, 0, 9, headroom=0.001) == 101  # rounded up
    assert container_budget(0, 0, 0) == 0


def test_with_one_worker_and_no_headroom_it_is_the_naive_sum():
    for fixed, worker in ((0, 0), (1, 2), (3 * GIB, 7 * MIB)):
        naive = baseline.container_budget(fixed, worker, 1)
        assert container_budget(fixed, worker, 1, headroom=0) == naive


def test_heap_target_by_hand():
    assert heap_target(500, 1000) == 900
    assert heap_target(0, 1000, headroom=0.25) == 750
    assert heap_target(5, 15, headroom=0.1) == 13  # what is kept free is rounded up
    assert heap_target(899, 1000) == 900


@pytest.mark.parametrize("live", [900, 901, 1000, 5000])
def test_a_soft_limit_that_is_not_above_the_live_set_is_refused(live):
    with pytest.raises(ValueError, match=f"no soft limit fits: 900 .* {live} are alive"):
        heap_target(live, 1000)


def test_a_soft_limit_lies_between_the_live_set_and_the_hard_limit():
    pick, refused = random.Random(1), 0
    for _ in range(500):
        live, hard, headroom = (
            pick.randrange(300),
            pick.randrange(1, 300),
            pick.uniform(0.001, 0.999),
        )
        try:
            target = heap_target(live, hard, headroom=headroom)
        except ValueError:
            refused += 1
            continue
        assert live < target < hard and isinstance(target, int)
        assert target <= heap_target(live, hard + pick.randrange(50), headroom=headroom)
    assert 0 < refused < 500


@pytest.mark.parametrize("headroom", [0, 1, -0.1, 1.5, float("nan"), float("inf")])
def test_a_heap_needs_some_room_below_the_hard_limit(headroom):
    with pytest.raises(ValueError, match="headroom"):
        heap_target(1, 1000, headroom=headroom)


def test_split_by_hand():
    assert split_cache(100, 30, 50) == (50, 20)
    assert split_cache(100, 30, 500) == (70, 0)  # the hot part does not fit
    assert split_cache(100, 30, 0) == (0, 70)
    assert split_cache(100, 100, 50) == (0, 0) == split_cache(0, 0, 0)
    split = split_cache(16 * GIB, 4 * GIB, 5 * GIB)
    assert split.buffer_bytes == 5 * GIB and split.page_cache_bytes == 7 * GIB


def test_the_parts_of_a_split_add_up_and_are_never_negative():
    pick = random.Random(2)
    for _ in range(500):
        private, hot = pick.randrange(200), pick.randrange(200)
        limit = private + pick.randrange(200)
        buffer, page_cache = split_cache(limit, private, hot)
        assert buffer >= 0 and page_cache >= 0 and buffer <= hot
        assert private + buffer + page_cache == limit
        assert buffer <= split_cache(limit + 1, private, hot).buffer_bytes


def test_private_memory_above_the_limit_is_refused():
    with pytest.raises(ValueError, match="101 bytes alone exceeds the limit of 100"):
        split_cache(100, 101, 0)


def test_page_tables_by_hand():
    assert pages_for_shared_buffer(GIB) == 262_144
    assert page_table_bytes(GIB, 1) == 2 * MIB
    assert page_table_bytes(GIB, 100) == 200 * MIB
    assert pages_for_shared_buffer(GIB, 2 * MIB) == 512
    assert page_table_bytes(GIB, 100, page_bytes=2 * MIB) == 400 * KIB
    assert [pages_for_shared_buffer(n) for n in (0, 1, 4096, 4097)] == [0, 1, 1, 2]


def test_graph_by_hand():
    # Ten rows: 10*3*4 for the vectors, 10*2*2*8 for the lowest layer, 10*2/1*8 above, 10*64 fixed.
    assert graph_index_bytes(10, 3, 2) == 120 + 320 + 160 + 640
    plain = graph_index_bytes(10, 3, 5, component_bytes=1, link_bytes=1, row_overhead_bytes=0)
    assert plain == 30 + 100 + 13  # 12.5 rounded up
    assert graph_index_bytes(0, 3, 2) == 0


CASES = [
    (lambda a, b, c: container_budget(a, b, c), (0, 0, 0)),
    (lambda a, b, c: container_budget(a, b, 3, headroom=c / 100), (0, 0, 0)),
    (lambda a, b, _: page_table_bytes(a, b), (0, 0, 0)),
    (lambda a, b, c: graph_index_bytes(a, b, c), (0, 1, 2)),
    (lambda a, b, c: graph_index_bytes(5, 9, a, component_bytes=b, link_bytes=c), (2, 1, 1)),
]


@pytest.mark.parametrize(("formula", "least"), CASES)
def test_more_of_anything_never_needs_less(formula, least):
    pick = random.Random(1)
    for _ in range(300):
        smaller = [low + pick.randrange(200) for low in least]
        larger = [value + pick.randrange(3) for value in smaller]
        assert formula(*smaller) <= formula(*larger)
        assert isinstance(formula(*smaller), int)


def test_larger_pages_never_need_larger_tables():
    tables = [page_table_bytes(3 * GIB + 1, 50, page_bytes=4096 << shift) for shift in range(12)]
    assert tables == sorted(tables, reverse=True)


@pytest.mark.parametrize("bad", [-1, 0.5, 1.0, True, "1", None, float("nan")])
@pytest.mark.parametrize(
    "call",
    [
        lambda bad: container_budget(bad, 1, 1),
        lambda bad: container_budget(1, bad, 1),
        lambda bad: container_budget(1, 1, bad),
        lambda bad: heap_target(bad, GIB),
        lambda bad: heap_target(0, bad),
        lambda bad: split_cache(bad, 0, 0),
        lambda bad: split_cache(GIB, bad, 0),
        lambda bad: split_cache(GIB, 0, bad),
        lambda bad: pages_for_shared_buffer(bad),
        lambda bad: pages_for_shared_buffer(1, bad),
        lambda bad: page_table_bytes(1, bad),
        lambda bad: page_table_bytes(1, 1, entry_bytes=bad),
        lambda bad: graph_index_bytes(bad, 1, 2),
        lambda bad: graph_index_bytes(1, bad, 2),
        lambda bad: graph_index_bytes(1, 1, bad),
        lambda bad: graph_index_bytes(1, 1, 2, component_bytes=bad),
        lambda bad: graph_index_bytes(1, 1, 2, link_bytes=bad),
        lambda bad: graph_index_bytes(1, 1, 2, row_overhead_bytes=bad),
    ],
)
def test_what_is_no_size_or_count_is_refused(call, bad):
    with pytest.raises(ValueError):
        call(bad)


@pytest.mark.parametrize(
    "call",
    [
        lambda: container_budget(1, 1, 1, headroom=-0.1),
        lambda: container_budget(1, 1, 1, headroom=float("inf")),
        lambda: container_budget(1, 1, 1, headroom=float("nan")),
        lambda: pages_for_shared_buffer(GIB, 5000),
        lambda: pages_for_shared_buffer(GIB, 256),
        lambda: graph_index_bytes(1, 0, 2),
        lambda: graph_index_bytes(1, 1, 1),
    ],
)
def test_values_that_make_no_sense_are_refused(call):
    with pytest.raises(ValueError):
        call()
