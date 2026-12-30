import pytest

from velopt.reliability.independent_fallback import (
    NoIndependentTarget,
    Target,
    call_with_fallbacks,
    choose_fallbacks,
)
from velopt.reliability.independent_fallback.baseline import call_in_order

A1 = Target("a1", frozenset({"account:a", "gate"}))
A2 = Target("a2", frozenset({"account:a"}))
B = Target("b", frozenset({"account:b", "gate"}))
C = Target("c", frozenset({"account:c"}))


class Refused(ConnectionError):
    def __init__(self, resource=None):
        self.resource = resource


def run(targets, answers, **options):
    """``answers`` maps a name to the resource its refusal names; missing names answer."""
    sent, slept = [], []

    def send(target):
        sent.append(target.name)
        if target.name in answers:
            raise Refused(answers[target.name])
        return target.name

    result = call_with_fallbacks(
        targets, send, used_up=lambda e: e.resource, sleep=slept.append, **options
    )
    return result, sent, slept


def test_choice_skips_what_shares_and_keeps_the_order():
    choice = choose_fallbacks(A1, [A1, C, A2, B], {"account:a"})
    assert choice.targets == (C, B) and choice.skipped == {"a2": "account:a"}
    assert choose_fallbacks(A1, [A1, C, A2, B]).targets == (C, A2, B)
    assert choose_fallbacks(A1, [B, A2], {"gate", "account:a"}).targets == ()


def test_a_used_up_resource_is_not_tried_again():
    result, sent, slept = run([A1, A2, C], {"a1": "account:a", "a2": "account:a"})
    assert (result, sent, slept) == ("c", ["a1", "c"], [])


def test_an_unknown_reason_blames_only_the_target():
    result, sent, slept = run([A1, A2], {"a1": None}, pause=1)
    assert (result, sent, slept) == ("a2", ["a1", "a1", "a1", "a2"], [1, 2])


def test_fewer_attempts_when_an_independent_target_exists():
    result, sent, slept = run([A1, C], {"a1": None}, tries=4, tries_with_alternative=2, pause=1)
    assert (result, sent, slept) == ("c", ["a1", "a1", "c"], [1])


def test_nothing_independent_left_fails_quickly_with_the_reason():
    with pytest.raises(NoIndependentTarget) as failure:
        run([A1, A2], {"a1": "account:a"})
    error = failure.value
    assert error.used_up == {"account:a"} and error.skipped == {"a2": "account:a"}
    assert len(error.errors) == 1 and "a2 needs account:a" in str(error)
    assert isinstance(error.__cause__, Refused)


def test_other_errors_pass_at_once():
    sent = []

    def send(target):
        sent.append(target.name)
        raise ValueError("wrong request")

    with pytest.raises(ValueError):
        call_with_fallbacks([A1, C], send, used_up=lambda e: None)
    assert sent == ["a1"]


def test_the_same_answer_as_the_plain_list_with_fewer_sends():
    sent = []

    def send(target):
        sent.append(target.name)
        if "account:a" in target.uses:
            raise Refused("account:a")
        return target.name

    plain = call_in_order([A1, A2, B], send, sleep=lambda s: None)
    count, sent[:] = len(sent), []
    result = call_with_fallbacks([A1, A2, B], send, used_up=lambda e: e.resource)
    assert plain == result == "b" and len(sent) == 2 < count == 7
    with pytest.raises(Refused):
        call_in_order([A1], send, sleep=lambda s: None)


@pytest.mark.parametrize("options", [{"tries": 0}, {"tries_with_alternative": 4}, {"pause": -1}])
def test_bad_options(options):
    with pytest.raises(ValueError):
        call_with_fallbacks([A1], str, used_up=lambda e: None, **options)
    with pytest.raises(ValueError):
        call_with_fallbacks([], str, used_up=lambda e: None)
