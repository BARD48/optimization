import random

import pytest

from velopt.measurement.at_risk_slice import (
    ReferenceCase,
    baseline,
    found_beyond,
    only_found_by,
    plan_gate,
)
from velopt.measurement.at_risk_slice.benchmark import simulate

WORDS = {"only words": only_found_by("words")}


def cases(count, start=0, score=1.0, by=("a",), position=1):
    record = ReferenceCase(score, None if by is None else frozenset(by), position)
    return {start + n: record for n in range(count)}


def scores(records, value=None):
    return {key: record.score if value is None else value for key, record in records.items()}


def test_the_average_passes_and_the_slice_fails():
    reference, candidate = simulate(2000, only_words=0.04, seed=1)
    decision = plan_gate(reference, WORDS, margin=0.05).judge(candidate)
    assert baseline.average_passes(scores(reference), candidate, margin=0.05)
    assert decision.whole.verdict == "pass"
    assert decision.slices["only words"].verdict == "fail"
    assert decision.slices["only words"].difference == -1.0
    assert (decision.verdict, decision.exit_code) == ("fail", 1)


def test_membership_comes_from_the_reference_alone():
    reference = {**cases(40, by=("words",)), **cases(40, 100, by=("words", "meaning"))}
    reference[999] = ReferenceCase(0.0, frozenset())
    plan = plan_gate(reference, WORDS, margin=0.05)
    assert plan.members["only words"] == tuple(range(40))
    digest = plan.digest
    plan.judge(scores(reference, 0.0))
    plan.judge(scores(reference, 1.0))
    assert plan.members["only words"] == tuple(range(40)) and plan.digest == digest
    assert plan_gate(reference, WORDS, margin=0.05).digest == digest
    assert plan_gate(reference, WORDS, margin=0.06).digest != digest


def test_cases_beyond_the_new_pool_size():
    reference = {**cases(5, position=3), **cases(7, 10, position=30), 99: ReferenceCase(0.0)}
    plan = plan_gate(reference, {"deep": found_beyond(10)}, margin=0.05)
    assert plan.members["deep"] == tuple(range(10, 17)) and plan.unlabelled["deep"] == 0


@pytest.mark.parametrize(
    ("reference", "reason"),
    [
        (cases(100, by=("meaning",)), "0 cases"),
        ({**cases(5, by=("words",)), **cases(95, 100)}, "5 cases"),
        ({**cases(50, by=("words",)), **cases(1, 100, by=None)}, "not labelled"),
    ],
)
def test_an_empty_small_or_unlabelled_slice_is_never_passed(reference, reason):
    decision = plan_gate(reference, WORDS, margin=0.05).judge(scores(reference))
    group = decision.slices["only words"]
    assert group.verdict == "undecided" and reason in group.reason
    assert decision.verdict == "undecided" and decision.exit_code == 3


def test_a_missing_score_of_the_candidate_is_undecided():
    reference = cases(100, by=("words",))
    candidate = scores(reference)
    del candidate[5]
    decision = plan_gate(reference, WORDS, margin=0.05).judge(candidate)
    assert decision.verdict == "undecided" and "no score for 1" in decision.whole.reason


def test_no_change_in_a_small_slice_is_not_yet_proof():
    reference = cases(30, by=("words",))
    group = plan_gate(reference, WORDS, margin=0.05).judge(scores(reference)).slices["only words"]
    assert group.difference == 0.0 and group.low < -0.05 and group.verdict == "undecided"
    large = cases(200, by=("words",))
    assert plan_gate(large, WORDS, margin=0.05).judge(scores(large)).verdict == "pass"


def test_passes_are_rare_when_the_true_loss_is_the_margin():
    pick, passed = random.Random(1), 0
    reference = {n: ReferenceCase(1.0, frozenset({"words"})) for n in range(300)}
    plan = plan_gate(reference, WORDS, margin=0.05)
    for _ in range(400):
        candidate = {n: float(pick.random() >= 0.05) for n in range(300)}
        passed += plan.judge(candidate).verdict == "pass"
    assert passed <= 0.08 * 400


@pytest.mark.parametrize(("correction", "passing"), [("none", 3), ("holm", 3), ("bonferroni", 2)])
def test_several_slices_ask_for_more(correction, passing):
    # Three slices: two clearly fine, the third just below the level of a single question.
    reference = {
        **cases(400, by=("a",)),
        **cases(400, 1000, by=("b",)),
        **cases(50, 2000, by=("c",)),
    }
    rules = {name: only_found_by(name) for name in "abc"}
    decision = plan_gate(reference, rules, margin=0.05, correction=correction).judge(
        scores(reference)
    )
    third = decision.slices["c"]
    assert 0.05 / 3 < third.p < 0.05
    assert sum(g.verdict == "pass" for g in decision.slices.values()) == passing


def test_holm_stops_at_the_first_slice_that_does_not_get_through():
    reference = {**cases(50, by=("a",)), **cases(50, 100, by=("b",))}
    rules = {name: only_found_by(name) for name in "ab"}
    decision = plan_gate(reference, rules, margin=0.05).judge(scores(reference))
    assert [g.verdict for g in decision.slices.values()] == ["undecided", "undecided"]
    assert "one of 2 slices" in decision.slices["a"].reason


def test_identical_noisy_runs_look_worse_in_a_slice_chosen_by_success():
    """Why a second reference run should give the baseline scores."""
    pick = random.Random(3)

    def run():
        return {n: float(pick.random() < 0.8) for n in range(1000)}

    first, second, candidate = run(), run(), run()
    reference = {n: ReferenceCase(first[n], frozenset({"words"})) for n in first}
    same_run = plan_gate(reference, WORDS, margin=0.05).judge(candidate)
    assert same_run.slices["only words"].difference < -0.15
    assert same_run.slices["only words"].verdict == "fail"
    second_run = plan_gate(reference, WORDS, margin=0.05, baseline_scores=second).judge(candidate)
    assert abs(second_run.slices["only words"].difference) < 0.06


@pytest.mark.parametrize(
    "options",
    [
        {"margin": -0.1},
        {"margin": 0.1, "confidence": 0.4},
        {"margin": 0.1, "min_cases": 1},
        {"margin": 0.1, "correction": "hope"},
        {"margin": 0.1, "baseline_scores": {}},
    ],
)
def test_wrong_options_are_refused(options):
    with pytest.raises(ValueError):
        plan_gate(cases(3), WORDS, **options)


def test_wrong_scores_are_refused():
    with pytest.raises(ValueError):
        plan_gate(cases(3, score=2.0), WORDS, margin=0.1)
    with pytest.raises(ValueError):
        plan_gate(cases(40), WORDS, margin=0.1).judge({0: float("nan")})
