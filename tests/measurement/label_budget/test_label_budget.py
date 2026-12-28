import random
import threading
from collections import Counter

import pytest

from velopt.measurement.label_budget import LabelBudget, baseline
from velopt.measurement.label_budget.benchmark import paths


def test_the_first_values_get_a_place_and_the_rest_is_other():
    budget = LabelBudget(2)
    assert [budget.label(v) for v in "abcabcd"] == ["a", "b", "other", "a", "b", "other", "other"]
    assert budget.kept() == ["a", "b"] and budget.folded == 3


@pytest.mark.parametrize("limit", [1, 7, 60, 10_000])
@pytest.mark.parametrize("seed", range(4))
def test_totals_are_preserved(limit, seed):
    stream = paths(3000, seed)
    budget, every = LabelBudget(limit), baseline.count_by_label(stream)
    counts = Counter(budget.label(value) for value in stream)
    assert counts.total() == every.total() == 3000
    assert len(counts) <= limit + 1 and len(budget.kept()) <= limit
    assert counts["other"] == budget.folded
    assert all(count == every[label] for label, count in counts.items() if label != "other")


def test_a_reserved_value_keeps_its_place():
    budget = LabelBudget(2)
    budget.label("important")
    for number in range(100):
        budget.label(f"junk-{number}")
    assert budget.label("important") == "important"
    assert budget.kept() == ["important", "junk-0"]


def test_the_name_for_the_rest_takes_no_place():
    budget = LabelBudget(1)
    assert budget.label("other") == "other"
    assert budget.kept() == [] and budget.folded == 1
    assert budget.label("a") == "a"
    renamed = LabelBudget(1, other="(rest)")
    assert renamed.label("other") == "other" and renamed.label("x") == "(rest)"


def test_threads_never_exceed_the_limit_or_lose_a_count():
    budget, start = LabelBudget(20), threading.Barrier(8)
    results = [Counter() for _ in range(8)]

    def work(index):
        pick = random.Random(index)
        start.wait(10)
        for _ in range(3000):
            results[index][budget.label(str(pick.randrange(200)))] += 1

    threads = [threading.Thread(target=work, args=(index,)) for index in range(8)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(20)
        assert not thread.is_alive()
    counts = sum(results, Counter())
    assert counts.total() == 24_000
    assert len(budget.kept()) == 20 and set(counts) == {*budget.kept(), "other"}
    assert counts["other"] == budget.folded


def test_a_limit_below_one_is_refused():
    with pytest.raises(ValueError, match="limit"):
        LabelBudget(0)
