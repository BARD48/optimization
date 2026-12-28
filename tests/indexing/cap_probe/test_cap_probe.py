import pytest

from velopt.indexing.cap_probe import CappedMatches, baseline, matches_or_overflow

OTHER = [("other", 0.5)]


class Calls:
    """Counts what is read, scored and asked of the other path."""

    def __init__(self, count):
        self.count, self.read, self.scored, self.overflows = count, 0, [], 0

    def keys(self):
        for key in range(self.count):
            self.read += 1
            yield key

    def score(self, key):
        self.scored.append(key)
        return key / 10

    def on_overflow(self):
        self.overflows += 1
        return OTHER


@pytest.mark.parametrize("cap", [0, 1, 5])
@pytest.mark.parametrize("count", [0, 1, 2, 4, 5, 6, 7, 100])
def test_the_result_is_that_of_scoring_first(cap, count):
    usual, quick = Calls(count), Calls(count)
    expected = baseline.matches_or_overflow(usual.keys(), cap, usual.score, usual.on_overflow)
    result = matches_or_overflow(quick.keys(), cap, quick.score, quick.on_overflow)
    assert (result.matches, result.overflowed) == (expected.matches, expected.overflowed)
    assert result.overflowed is (count > cap)
    assert quick.read == min(count, cap + 1)
    assert quick.overflows == usual.overflows == (count > cap)
    assert quick.scored == ([] if count > cap else list(range(count)))
    assert result.scored == len(quick.scored)


def test_no_candidate_is_left_out_at_the_cap():
    assert matches_or_overflow("abc", 3, ord, list).matches == [("a", 97), ("b", 98), ("c", 99)]


def test_repeated_keys_count_as_they_come():
    assert matches_or_overflow("aaa", 2, ord, list) == CappedMatches([], True, 0)
    assert matches_or_overflow("aa", 2, ord, list).matches == [("a", 97)] * 2


def test_an_endless_source_ends():
    def endless():
        while True:
            yield 1

    source = endless()
    assert matches_or_overflow(source, 1000, float, lambda: OTHER).overflowed
    assert next(source) == 1  # it is still open, and the caller may close it
    source.close()


def test_errors():
    with pytest.raises(ValueError, match="cap"):
        matches_or_overflow([], -1, float, list)
    with pytest.raises(ZeroDivisionError):
        matches_or_overflow([0], 1, lambda key: 1 / key, list)
    with pytest.raises(ZeroDivisionError):
        matches_or_overflow([0, 1], 1, float, lambda: 1 / 0)
