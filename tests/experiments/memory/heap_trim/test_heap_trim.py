import weakref

import pytest

from experiments.memory.heap_trim import (
    baseline,
    in_chunks,
    optimized,
    run_and_trim,
    trim_heap,
    trim_unavailable,
)


@pytest.fixture
def calls(monkeypatch):
    """A C library that writes down how often it was asked, and gives something back once."""
    asked = []

    def trim(keep):
        asked.append(keep)
        return 1 if len(asked) == 1 else 0

    monkeypatch.setattr(optimized, "_find_trim", lambda: trim)
    return asked


def test_it_says_whether_something_was_returned(calls):
    assert trim_unavailable() is None
    assert trim_heap() is True and trim_heap() is False
    assert calls == [0, 0]


def test_the_result_is_that_of_the_work_and_the_heap_is_trimmed_once(calls):
    def work():
        return [n * 2 for n in range(5)]

    assert run_and_trim(work) == baseline.run(work) == [0, 2, 4, 6, 8]
    assert calls == [0]


def test_it_trims_after_the_work_has_let_go_of_its_data(calls, monkeypatch):
    class Block:
        pass

    alive = []

    def work():
        blocks = [Block() for _ in range(3)]
        alive.extend(map(weakref.ref, blocks))
        return len(blocks)

    seen = []
    monkeypatch.setattr(
        optimized,
        "_find_trim",
        lambda: lambda keep: seen.append([ref() is None for ref in alive]) or 1,
    )
    assert run_and_trim(work) == 3
    assert seen == [[True] * 3]


def test_an_error_passes_through_and_the_heap_is_trimmed(calls):
    def fail():
        raise KeyError("no data")

    with pytest.raises(KeyError, match="no data"):
        run_and_trim(fail)
    assert calls == [0]


def test_without_the_function_nothing_happens(monkeypatch):
    monkeypatch.setattr(optimized, "_find_trim", lambda: None)
    assert "glibc" in trim_unavailable()
    assert trim_heap() is False
    assert run_and_trim(lambda: 5) == 5


def test_the_real_function_leaves_living_data_alone():
    data = [bytes([n % 256]) * 3000 for n in range(2000)]
    del data[::2]
    expected = [bytes([n % 256]) * 3000 for n in range(1, 2000, 2)]
    assert trim_heap() in (True, False)
    assert data == expected


@pytest.mark.parametrize("size", [1, 2, 3, 7, 100])
def test_chunks_hold_every_item_in_order(size):
    chunks = list(in_chunks(iter(range(7)), size))
    assert [item for chunk in chunks for item in chunk] == list(range(7))
    assert all(len(chunk) == size for chunk in chunks[:-1]) and 1 <= len(chunks[-1]) <= size


def test_chunks_are_made_one_at_a_time():
    read = []
    chunks = in_chunks((read.append(n) or n for n in range(100)), 10)
    assert read == [] and next(chunks) == list(range(10)) and len(read) == 10
    assert list(in_chunks([], 3)) == []
    with pytest.raises(ValueError, match="size"):
        in_chunks([1], 0)
