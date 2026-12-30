import random

import pytest

from velopt.io.paced_reveal import PacedReveal, baseline, boundary_at_or_before

# Each entry is one character as a reader sees it.
CLUSTERS = [
    "a",
    " ",
    "e\u0301",
    "n\u0303\u0301",
    "\U0001f469\u200d\U0001f4bb",
    "\U0001f44d\U0001f3fd",
    "\U0001f1e6\U0001f1f9",
    "\U0001f1f3\U0001f1f4",
    "\u2764\ufe0f",
    "\r\n",
    "\u0915\u094d\u0937\u093f",
]


def edges(clusters):
    at, found = 0, {0}
    for cluster in clusters:
        at += len(cluster)
        found.add(at)
    return found


def test_cuts_fall_between_characters():
    pick = random.Random(1)
    for _ in range(300):
        clusters = [pick.choice(CLUSTERS) for _ in range(8)]
        text = "".join(clusters)
        allowed = edges(clusters)
        for position in range(len(text) + 1):
            assert boundary_at_or_before(text, position) == max(
                edge for edge in allowed if edge <= position
            )


@pytest.mark.parametrize("seed", range(150))
def test_what_is_shown_is_a_prefix_and_in_the_end_everything(seed):
    pick = random.Random(seed)
    clusters = [pick.choice(CLUSTERS) for _ in range(pick.randint(1, 150))]
    text, allowed = "".join(clusters), edges(clusters)
    reveal = PacedReveal(settle=0.2)
    now, sent, view = 0.0, 0, ""
    while sent < len(clusters):
        step = pick.randint(1, 30)
        reveal.push("".join(clusters[sent : sent + step]), now)
        sent += step
        until = now + pick.uniform(0, 1)
        while now < until:
            now += pick.uniform(0.01, 0.1)
            view += reveal.take(now)
            assert view == reveal.shown and text.startswith(view) and len(view) in allowed
    reveal.end(now)
    view += reveal.take(now + 0.5)
    assert view == text and reveal.pending == 0


def test_a_piece_is_spread_over_the_time_since_the_one_before():
    reveal = PacedReveal(slowest=1, fastest=1000, settle=0)
    reveal.push("x" * 30, 0.0)
    assert reveal.take(0.15) == "x" * 15  # the first one over first_span
    assert reveal.take(0.3) == "x" * 15
    reveal.push("y" * 50, 0.5)
    assert [len(reveal.take(0.5 + 0.1 * n)) for n in range(1, 6)] == [10] * 5


def test_the_speeds_and_the_lag_limit():
    slow = PacedReveal(slowest=10, fastest=100, settle=0)
    slow.push("ab", 0)
    slow.push("cd", 5)
    assert len(slow.take(5.2)) >= 2
    fast = PacedReveal(slowest=10, fastest=100, max_lag=2, settle=0)
    fast.push("x" * 100, 0)
    assert len(fast.take(0.5)) == 50
    flood = PacedReveal(slowest=10, fastest=100, max_lag=2, settle=0)
    flood.push("x" * 1000, 0)
    assert len(flood.take(1)) == 500 and len(flood.take(2)) == 500


def test_no_lasting_delay_when_input_is_faster_than_fastest():
    reveal = PacedReveal(fastest=100, max_lag=1, settle=0)
    worst = 0
    for step in range(2000):
        now = step * 0.1
        reveal.push("x" * 50, now)  # five times the highest speed
        reveal.take(now)
        worst = max(worst, reveal.pending)
    assert worst <= 50 * 10 + 50  # no more than what arrives in about max_lag


def test_the_end_shows_the_rest_in_bounded_time():
    reveal = PacedReveal(slowest=1, fastest=2, max_lag=100, finish_within=0.5)
    reveal.push("x" * 100, 0)
    reveal.end(0)
    assert 0 < len(reveal.take(0.25)) < 100
    reveal.take(0.5)
    assert reveal.pending == 0
    with pytest.raises(RuntimeError):
        reveal.push("y", 1)


def test_the_last_character_is_held_until_it_cannot_grow():
    reveal = PacedReveal(settle=0.5)
    reveal.push("cafe", 0)
    assert reveal.take(0.4) == "caf"
    reveal.push("\u0301 \U0001f469\u200d", 0.4)
    assert reveal.take(5) == "e\u0301 "
    assert reveal.take(50) == ""  # an open joiner waits for its partner
    reveal.push("\U0001f4bb", 50)
    assert reveal.take(60) == "\U0001f469\u200d\U0001f4bb"


def test_a_correction_is_silent_or_reported():
    reveal = PacedReveal(slowest=10, fastest=10, max_lag=100, settle=0)
    reveal.push("recognise speech", 0)
    assert reveal.take(0.5) == "recog"
    assert reveal.correct("recognition", 0.5) is None
    assert reveal.take(1.0) == "nitio"
    assert reveal.correct("wreck a nice beach", 1.0) == 0 and reveal.shown == ""
    reveal.end(1.0)
    assert reveal.take(2.0) == "wreck a nice beach"
    assert reveal.correct("wreck a nice peach", 2.0) == 13
    assert reveal.shown == "wreck a nice " and reveal.take(3.0) == "peach"


def test_a_correction_that_adds_a_mark_to_a_shown_character_is_reported():
    reveal = PacedReveal(settle=0)
    reveal.push("be", 0)
    assert reveal.take(1) == "be"
    assert reveal.correct("be\u0301", 1) == 1 and reveal.shown == "b"
    assert reveal.take(2) == "e\u0301"


@pytest.mark.parametrize("seed", range(100))
def test_random_corrections_keep_the_view_right(seed):
    pick = random.Random(seed)
    reveal = PacedReveal()
    view, text, now = "", "", 0.0
    for _ in range(40):
        now += pick.uniform(0, 0.3)
        if pick.random() < 0.3:
            text = text[: pick.randint(0, len(text))] + pick.choice(CLUSTERS)
            keep = reveal.correct(text, now)
            if keep is not None:
                view = view[:keep]
        else:
            piece = "".join(pick.choice(CLUSTERS) for _ in range(pick.randint(1, 5)))
            text += piece
            reveal.push(piece, now)
        view += reveal.take(now + 0.05)
        now += 0.05
        assert view == reveal.shown and text.startswith(view)
    reveal.end(now)
    assert view + reveal.take(now + 1) == text


def test_the_baseline_and_the_arguments():
    usual = baseline.ShowAtOnce()
    usual.push("abc", 0)
    assert usual.take(0) == "abc" and usual.pending == 0
    for options in (
        {"slowest": 0},
        {"fastest": 1},
        {"shortest_span": 0},
        {"first_span": 0},
        {"max_lag": 0},
        {"settle": -1},
    ):
        with pytest.raises(ValueError):
            PacedReveal(**options)
