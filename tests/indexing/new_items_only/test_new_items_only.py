import random

import pytest

from velopt.indexing.new_items_only import Rescorer, baseline


class Scorer:
    def __init__(self, score):
        self.score, self.calls = score, []

    def __call__(self, items):
        self.calls.append(list(items))
        return [self.score(item) for item in items]


def test_every_pass_ranks_as_if_all_were_scored():
    pick = random.Random(22)
    for _ in range(100):
        scorer = Scorer(lambda item: item * 7919 % 5)
        rescorer = Rescorer(scorer)
        seen = set()
        for _ in range(6):
            pool = pick.choices(range(30), k=pick.randrange(20))
            expected = baseline.rank_all(Scorer(scorer.score), pool)
            before = len(scorer.calls)
            assert rescorer.rank(iter(pool)) == expected
            new = [item for item in dict.fromkeys(pool) if item not in seen]
            assert scorer.calls[before:] == ([new] if new else [])
            seen.update(pool)
        assert rescorer.scored == len(seen) and rescorer.calls == len(scorer.calls)


def test_nothing_new_means_no_call():
    scorer = Scorer(len)
    rescorer = Rescorer(scorer)
    assert rescorer.rank([]) == [] and scorer.calls == []
    first = rescorer.rank(["a", "bbb", "cc"])
    assert first == [("bbb", 3), ("cc", 2), ("a", 1)]
    assert rescorer.rank(["cc", "a", "bbb"]) == first
    assert rescorer.rank(["a"]) == [("a", 1)]
    assert len(scorer.calls) == 1


def test_items_are_known_by_identity():
    scorer = Scorer(lambda row: row["points"])
    rescorer = Rescorer(scorer, identity=lambda row: row["id"])
    old, copy = {"id": 1, "points": 5}, {"id": 1, "points": 9}
    assert rescorer.rank([old, copy]) == [(old, 5)]
    assert rescorer.rank([copy, {"id": 2, "points": 5}]) == [(copy, 5), ({"id": 2, "points": 5}, 5)]


@pytest.mark.parametrize("answer", [[], [1.0], [1.0, 2.0, 3.0], [1.0, float("nan")]])
def test_a_wrong_answer_is_refused_and_forgotten(answer):
    answers = iter([answer, [1.0, 2.0]])
    rescorer = Rescorer(lambda items: next(answers))
    with pytest.raises(ValueError, match="score"):
        rescorer.rank(["a", "b"])
    assert rescorer.scored == rescorer.calls == 0
    assert rescorer.rank(["a", "b"]) == [("b", 2.0), ("a", 1.0)]


def test_after_an_error_the_pass_can_be_repeated():
    broken = True

    def score_many(items):
        if broken:
            raise ConnectionError("scorer is away")
        return [1.0] * len(items)

    rescorer = Rescorer(score_many)
    with pytest.raises(ConnectionError):
        rescorer.rank(["a"])
    broken = False
    assert rescorer.rank(["a", "b"]) == [("a", 1.0), ("b", 1.0)]
