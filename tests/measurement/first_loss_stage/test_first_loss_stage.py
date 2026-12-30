import pytest

from velopt.measurement import SelectionCase, SelectionStage, first_loss
from velopt.measurement.first_loss_stage import CUT, DROPPED, NEVER_ENTERED, baseline
from velopt.measurement.first_loss_stage.benchmark import selections


def case(right, *stages, group="all"):
    return SelectionCase(
        right,
        [SelectionStage(f"s{n}", "run", items, limit) for n, (items, limit) in enumerate(stages)],
        group,
    )


@pytest.mark.parametrize(
    ("stages", "expected"),
    [
        ([("bc", None), ("abc", None)], ("s0", NEVER_ENTERED, None)),
        ([("bca", 2), ("a", None)], ("s0", CUT, 3)),
        ([("ab", None), ("b", None)], ("s1", DROPPED, None)),
        ([("ab", None), ("ba", 1)], ("s1", CUT, 2)),
        ([("ab", None), ("ab", 0)], ("s1", CUT, 1)),
    ],
)
def test_the_first_stage_that_loses_the_item_and_how(stages, expected):
    report = first_loss([case(["a"], *[(list(items), limit) for items, limit in stages])])
    (loss,) = report.losses
    assert (loss.stage, loss.how, loss.rank) == expected
    assert report.by_stage()[loss.stage] == 1 and report.survived == {}


def test_one_representative_is_enough_and_may_change_between_stages():
    report = first_loss([case([["a", "b"]], (["a", "x"], 1), (["b"], 1))])
    assert report.losses == () and report.survived == {"all": 1}


def test_an_item_added_back_later_is_marked():
    (loss,) = first_loss([case(["a"], (["b"], None), (["a"], None))]).losses
    assert loss.how == NEVER_ENTERED and loss.recovered


def test_several_right_items_and_groups_are_counted_apart():
    cases = [
        case(["a", "b", "c"], (["a", "b"], None), (["a"], None), group="x"),
        case(["a"], (["a"], None), (["a"], None), group="y"),
    ]
    report = first_loss(cases)
    assert report.total == {"x": 3, "y": 1} and report.survived == {"x": 1, "y": 1}
    assert report.counts["x"] == {("s1", DROPPED): 1, ("s0", NEVER_ENTERED): 1}
    assert report.counts["y"] == {}
    assert report.by_stage() == {"s0": 1, "s1": 1}


def test_stages_of_different_runs_or_shapes_are_refused():
    mixed = SelectionCase(["a"], [SelectionStage("f", 1, []), SelectionStage("g", 2, [])])
    with pytest.raises(ValueError, match="runs"):
        first_loss([mixed])
    with pytest.raises(ValueError, match="instead"):
        first_loss([case(["a"], ([], None)), case(["a"], ([], None), ([], None))])
    for bad in (case([], ([], None)), case([[]], ([], None)), SelectionCase(["a"], [])):
        with pytest.raises(ValueError):
            first_loss([bad])
    with pytest.raises(ValueError, match="limit"):
        SelectionStage("f", 1, [], limit=-1)


def test_no_cases_is_an_empty_report():
    assert first_loss([]).by_stage() == {}


@pytest.mark.parametrize("seed", range(5))
def test_every_right_item_is_counted_once_and_the_end_score_agrees(seed):
    cases = selections(300, seed)
    report = first_loss(cases)
    found, total = baseline.end_recall(cases)
    assert sum(report.survived.values()) == found and sum(report.total.values()) == total
    assert found + len(report.losses) == total
