import math

import pytest

from velopt.concurrency.own_echo import EchoCheck, EchoVerdict, baseline
from velopt.concurrency.own_echo.benchmark import FLOOR, FRAMES, SUITE, case


def fed(item, *, lose_sent=(), lose_heard=(), order=None, **options):
    check = EchoCheck(floor=FLOOR, **options)
    for frame in order or range(FRAMES):
        if frame not in lose_sent:
            check.sent(frame, item.sent[frame])
        if frame not in lose_heard:
            check.received(frame, item.heard[frame])
    return check


def verdicts(kind, strength=1.0, seeds=range(100)):
    return [fed(case(kind, seed, strength)).judge().verdict for seed in seeds]


def test_echoes_are_mostly_recognised_and_the_delay_is_found():
    found = verdicts("echo")
    assert found.count(EchoVerdict.ECHO) >= 90
    check = EchoCheck(floor=0.0)
    sent = case("echo", 1).sent
    for frame, level in enumerate(sent):
        check.sent(frame, level)
        check.received(frame, 0.3 * sent[frame - 9] if frame >= 9 else 0.0)
    evidence = check.judge()
    assert evidence.verdict is EchoVerdict.ECHO and evidence.delay == 9
    assert evidence.gain == pytest.approx(0.3) and evidence.correlation == pytest.approx(1)
    assert check.judge(near=9, spread=1) == evidence
    assert check.judge(near=20).verdict is EchoVerdict.OTHER


@pytest.mark.parametrize("strength", [0.6, 1.0, 2.0, 5.0])
def test_input_over_an_echo_is_never_dropped(strength):
    assert EchoVerdict.ECHO not in verdicts("mixed", strength)


def test_very_weak_input_is_lost_with_the_echo_which_is_the_limit():
    assert verdicts("mixed", 0.1).count(EchoVerdict.ECHO) > 50


def test_input_without_an_echo_is_never_dropped():
    assert EchoVerdict.ECHO not in verdicts("other", seeds=range(300))


def test_a_steady_sound_added_to_the_echo_is_not_an_echo():
    item = case("echo", 4)
    check = EchoCheck(floor=FLOOR)
    for frame in range(FRAMES):
        check.sent(frame, item.sent[frame])
        check.received(frame, item.heard[frame] + 0.3)
    assert check.judge().verdict is EchoVerdict.OTHER


def test_constant_and_silent_series_are_undecided():
    assert set(verdicts("flat", seeds=range(10))) == {EchoVerdict.UNDECIDED}
    for sent, heard in [(0.0, 0.0), (0.0, 0.5), (0.5, 0.0)]:
        check = EchoCheck(floor=0.02)
        for frame in range(80):
            check.sent(frame, sent)
            check.received(frame, heard)
        assert check.judge().verdict is EchoVerdict.UNDECIDED
    item = case("echo", 2)
    check = EchoCheck(floor=0.02)
    for frame in range(80):
        check.sent(frame, item.sent[frame])
        check.received(frame, 0.2)
    assert check.judge().verdict is EchoVerdict.UNDECIDED


def test_too_few_frames_are_undecided():
    assert EchoCheck(floor=0.02).judge() == EchoCheck(floor=0.02).judge()
    assert EchoCheck(floor=0.02).judge().verdict is EchoVerdict.UNDECIDED
    item = case("echo", 3)
    check = EchoCheck(floor=FLOOR)
    for frame in range(19):
        check.sent(frame, item.sent[frame])
        check.received(frame, item.heard[frame])
    evidence = check.judge()
    assert evidence.verdict is EchoVerdict.UNDECIDED and evidence.frames == 19


def test_gaps_are_left_out_and_recent_frames_without_a_partner_give_no_echo():
    item = case("echo", 5)
    whole = fed(item).judge()
    assert whole.verdict is EchoVerdict.ECHO
    gaps = fed(item, lose_sent=range(20, 90, 7), lose_heard=range(23, 90, 9)).judge()
    assert gaps.delay == whole.delay and gaps.frames < whole.frames
    assert fed(item, lose_sent=range(60, 90)).judge().verdict is not EchoVerdict.ECHO


def test_late_frames_count_and_frames_older_than_the_ring_do_not():
    item = case("echo", 6)
    order = list(range(FRAMES))
    order[40], order[45] = order[45], order[40]
    check = fed(item, order=order)
    assert check.judge() == fed(item).judge()
    before = check.judge()
    check.received(-1000, 9.0)
    check.sent(-1000, 9.0)
    assert check.judge() == before


def test_memory_is_fixed():
    check = EchoCheck(floor=0.0, window=20, max_delay=5, min_frames=10)
    for frame in range(10_000):
        check.sent(frame, frame % 5)
        check.received(frame, frame % 5)
    assert len(check._sent._slots) == len(check._received._slots) == 50
    assert check.judge().verdict is EchoVerdict.ECHO


@pytest.mark.parametrize(
    "options",
    [{"floor": -1}, {"max_delay": -1}, {"min_frames": 1}, {"match": 0}, {"variation": 0},
     {"excess_limit": 0}, {"recent": 99}],
)  # fmt: skip
def test_wrong_settings_are_refused(options):
    with pytest.raises(ValueError):
        EchoCheck(**{"floor": 0.0, **options})


def test_wrong_levels_are_refused():
    for level in (-0.1, math.nan, math.inf):
        with pytest.raises(ValueError):
            EchoCheck(floor=0.0).sent(0, level)


def test_the_benchmark_loses_no_clear_input_and_spares_calls():
    cases = SUITE.datasets["medium"]()
    every, checked = (variant.run(cases) for variant in SUITE.variants)
    assert SUITE.equivalent(every, checked)
    assert checked.calls < every.calls
    judge = baseline.AlwaysJudge(bool)
    assert judge.wanted(1) and judge.calls == 1
