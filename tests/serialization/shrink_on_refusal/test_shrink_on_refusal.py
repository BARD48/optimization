import math
import random
import re
import threading
from itertools import pairwise

import pytest

from velopt.serialization.shrink_on_refusal import (
    Passage,
    SizeRatio,
    SizeRefused,
    send_shrinking,
)
from velopt.serialization.shrink_on_refusal.benchmark import SUITE


class Receiver:
    """Counts ``weight`` units per character and refuses more than ``limit``."""

    def __init__(self, limit, weight=1.0, tell=False):
        self.limit, self.weight, self.tell, self.requests = limit, weight, tell, []

    def __call__(self, texts):
        self.requests.append(texts)
        actual = self.weight * sum(map(len, texts))
        if actual > self.limit:
            raise SizeRefused(actual=actual if self.tell else None)
        return "ok"


MARK = re.compile(r"(.*?)\[\.\.\. (\d+) characters left out\]", re.DOTALL)


def test_a_request_that_fits_is_sent_unchanged():
    receiver, texts = Receiver(100), ["a" * 60, "", "b" * 40]
    result = send_shrinking(receiver, [Passage(text) for text in texts], limit=100)
    assert (result.answer, result.attempts, result.left_out) == ("ok", 1, 0)
    assert all(sent is text for sent, text in zip(receiver.requests[0], texts, strict=True))
    assert send_shrinking(Receiver(1), [], limit=1).answer == "ok"


def test_after_a_refusal_the_least_valuable_part_is_cut_and_marked():
    receiver = Receiver(1000, weight=1.2)
    passages = [
        Passage("k" * 100, math.inf),
        Passage("l" * 400, value=1),
        Passage("h" * 450, value=5),
    ]
    result = send_shrinking(receiver, passages, limit=1000)
    first, second = receiver.requests
    assert first == [passage.text for passage in passages]
    assert (second[0], second[2]) == (first[0], first[2]) and result.attempts == 2
    kept, missing = MARK.fullmatch(second[1]).groups()
    assert first[1].startswith(kept) and len(kept) + int(missing) == 400
    assert result.left_out == int(missing) > 0
    assert sum(map(len, second)) <= 0.75 * 950


def test_less_valuable_parts_go_completely_before_better_ones_are_touched():
    receiver = Receiver(300, weight=1.0)
    passages = [Passage(c * 200, value) for c, value in (("a", 3), ("b", 1), ("c", 2), ("d", 1))]
    result = send_shrinking(receiver, passages, limit=300)
    (texts,) = receiver.requests
    assert texts[0] == "a" * 200
    assert MARK.fullmatch(texts[3]).groups() == ("", "200")  # of equal ones, the last goes first
    assert MARK.fullmatch(texts[1]).groups() == ("", "200")
    kept, missing = MARK.fullmatch(texts[2]).groups()
    assert 0 < len(kept) < 200 and result.left_out == 400 + int(missing)


def test_the_cut_is_as_small_as_the_budget_allows():
    pick = random.Random(2)
    for _ in range(200):
        passages = [Passage("x" * pick.randint(0, 300), pick.choice([1, 2, 3])) for _ in range(4)]
        limit = pick.randint(150, 900)
        receiver = Receiver(limit)
        result = send_shrinking(receiver, passages, limit=limit)
        sent, whole = receiver.requests[0], sum(len(p.text) for p in passages)
        assert result.attempts == 1 and sum(map(len, sent)) <= limit
        assert (result.left_out == 0) == (whole <= limit)
        if whole > limit:
            assert sum(map(len, sent)) >= limit - 30  # at most about one mark is wasted


def test_the_number_of_attempts_is_bounded_and_the_last_refusal_is_raised():
    receiver = Receiver(1, weight=1.0)
    with pytest.raises(SizeRefused):
        send_shrinking(receiver, [Passage("x" * 10_000)], limit=10_000, attempts=4)
    sizes = [sum(map(len, texts)) for texts in receiver.requests]
    assert len(sizes) == 4
    assert all(after <= 0.75 * before for before, after in pairwise(sizes))


def test_protected_parts_are_never_cut():
    receiver = Receiver(50)
    with pytest.raises(SizeRefused):
        send_shrinking(receiver, [Passage("x" * 100, math.inf), Passage("y" * 20)], limit=200)
    assert [texts[0] for texts in receiver.requests] == ["x" * 100] * 2
    assert receiver.requests[1][1] == "[...]"  # no more to cut, so there was no third request
    receiver = Receiver(500)  # above our estimate, but the receiver decides
    assert send_shrinking(receiver, [Passage("x" * 100, math.inf)], limit=50).answer == "ok"


def test_other_errors_pass_at_once():
    calls = []

    def send(texts):
        calls.append(texts)
        raise ConnectionError("down")

    ratio = SizeRatio()
    with pytest.raises(ConnectionError):
        send_shrinking(send, [Passage("x" * 100)], limit=1000, ratio=ratio)
    assert len(calls) == 1 and ratio.factor == 1.0


def test_what_was_learned_spares_the_next_refusal():
    ratio, receiver = SizeRatio(), Receiver(1000, weight=1.3)
    request = [Passage("x" * 990)]
    assert send_shrinking(receiver, request, limit=1000, ratio=ratio).attempts == 2
    assert 1.3 < ratio.factor < 1.4
    again = send_shrinking(receiver, request, limit=1000, ratio=ratio)
    assert again.attempts == 1 and again.left_out > 0
    small = [Passage("x" * 700)]  # what fits also after the correction is left alone
    before = ratio.factor
    assert send_shrinking(receiver, small, limit=1000, ratio=ratio).left_out == 0
    assert ratio.factor == before


def test_the_size_the_receiver_names_is_used():
    ratio, receiver = SizeRatio(), Receiver(1000, weight=3.0, tell=True)
    result = send_shrinking(receiver, [Passage("x" * 1000)], limit=1000, ratio=ratio)
    assert result.attempts == 2 and ratio.factor == pytest.approx(3.0)
    blind = Receiver(1000, weight=3.0)
    assert send_shrinking(blind, [Passage("x" * 1000)], limit=1000, attempts=9).attempts > 2


def test_the_learned_ratio_is_bounded_and_fades():
    ratio, receiver = SizeRatio(highest=2.0), Receiver(1, tell=True, weight=1000)
    with pytest.raises(SizeRefused):
        send_shrinking(receiver, [Passage("x" * 1000)], limit=1000, ratio=ratio, attempts=5)
    assert ratio.factor == 2.0
    generous = Receiver(1000)
    left_out = []
    while ratio.factor > 1.0:
        result = send_shrinking(generous, [Passage("x" * 1000)], limit=1000, ratio=ratio)
        left_out.append(result.left_out)
    assert left_out[0] > 500 and left_out == sorted(left_out, reverse=True)


def test_another_measure_is_respected():
    def measure(text):
        return len(text.encode())

    sizes = []

    def send(texts):
        sizes.append(sum(measure(text) for text in texts))
        return "ok"

    passages = [Passage("çığ öşü " * 50, 1), Passage("plain " * 20, 2)]
    result = send_shrinking(send, passages, limit=300, measure=measure)
    assert result.left_out and 260 <= sizes[0] <= 300


def test_a_text_that_looks_like_a_mark_is_nothing_special():
    text = "[... 7 characters left out] " * 20
    receiver = Receiver(300)
    result = send_shrinking(receiver, [Passage(text)], limit=300)
    (sent,) = receiver.requests[0]
    assert sent.endswith(f"[... {result.left_out} characters left out]")
    assert text.startswith(sent[: len(text) - result.left_out])


def test_threads_can_share_a_ratio():
    ratio = SizeRatio(highest=8)

    def learn(number):
        for step in range(200):
            ratio.raise_to(1 + (step * number % 50) / 10)

    threads = [threading.Thread(target=learn, args=(n,), daemon=True) for n in range(1, 5)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(5)
        assert not thread.is_alive()
    assert ratio.factor == 1 + 49 / 10


@pytest.mark.parametrize("options", [{"limit": 0}, {"share": 0}, {"share": 1}, {"attempts": 0}])
def test_wrong_options_are_refused_before_sending(options):
    with pytest.raises(ValueError, match="limit"):
        send_shrinking(pytest.fail, [Passage("x")], **{"limit": 10, **options})
    with pytest.raises(ValueError, match="highest"):
        SizeRatio(highest=0.5)


def test_the_benchmark_shows_that_every_request_is_answered():
    requests = SUITE.datasets["small"]()
    expected, result = (variant.run(requests) for variant in SUITE.variants)
    assert SUITE.equivalent(expected, result)
    assert None in expected.answers and None not in result.answers
