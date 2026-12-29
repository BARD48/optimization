import asyncio
import random

import pytest

from velopt.concurrency.learned_judge import Case, LearnedJudge
from velopt.concurrency.learned_judge.baseline import AlwaysExpensive
from velopt.concurrency.learned_judge.optimized import _below

FILLER = [f"word{n}" for n in range(60)]
MARKS = ("alpha", "beta", "gamma")


def case(number, group="a", marked=None):
    pick = random.Random(number)
    words = pick.sample(FILLER, 5)
    if pick.random() < 0.4 if marked is None else marked:
        words.append(pick.choice(MARKS))
    return Case(" ".join(words), group, key=f"k{number}")


def truth(item):
    return any(mark in item.text for mark in MARKS)


class Expert:
    def __init__(self, rule=truth):
        self.rule, self.calls = rule, 0

    async def __call__(self, item):
        self.calls += 1
        return self.rule(item)


def made(expert=None, *, logged=1200, rule=truth, **options):
    expert = expert or Expert()
    judge = LearnedJudge(expert, **{"version": "1", "epochs": 4, **options})
    for number in range(logged):
        item = case(number)
        judge.add(item, rule(item), version="1")
    return judge, expert


def ask(judge, items):
    async def work():
        return [await judge.judge(item) for item in items]

    return asyncio.run(work())


FRESH = [case(n) for n in range(5000, 5600)]


def test_the_binomial_bound_matches_a_direct_sum():
    direct = sum(__import__("math").comb(20, i) * 0.1**i * 0.9 ** (20 - i) for i in range(4))
    assert _below(3, 20, 0.1) == pytest.approx(direct)
    assert _below(0, 59, 0.05) <= 0.05 < _below(0, 58, 0.05)


def test_shadow_decides_nothing_and_records_agreement():
    judge, expert = made()
    judge.train()
    verdicts = ask(judge, FRESH[:200])
    assert expert.calls == 200 and {v.by for v in verdicts} == {"expensive"}
    assert judge.counts.shadow_confident > 100 and judge.counts.shadow_disagreed <= 10


def test_live_saves_calls_and_stays_close_to_the_baseline():
    judge, expert = made()
    judge.train()
    judge.go_live()
    ours = ask(judge, FRESH)
    usual = asyncio.run(_all(AlwaysExpensive(Expert(), version="1"), FRESH))
    differ = sum(a.yes != b.yes for a, b in zip(ours, usual, strict=True))
    assert expert.calls < 150 and differ <= 0.05 * len(FRESH)
    assert judge.counts.learned + expert.calls == len(FRESH)
    assert 0 < judge.counts.checked <= 60
    assert all(v.version == "1" and v.probability is not None for v in ours)


async def _all(judge, items):
    return [await judge.judge(item) for item in items]


def test_unknown_groups_are_never_decided_cheaply():
    judge, _ = made(check_share=0.01)
    judge.train()
    judge.go_live()
    verdicts = ask(judge, [case(n, group="new") for n in range(100)])
    assert {v.by for v in verdicts} == {"expensive"}
    assert judge.borders.groups == {"a"}


def test_a_group_with_few_examples_is_not_decided():
    judge, _ = made()
    for number in range(20):
        judge.add(case(9000 + number, "rare"), truth(case(9000 + number)), version="1")
    assert judge.train().groups == {"a"}


def test_random_verdicts_and_the_frequent_answer_never_pass():
    pick = random.Random(3)
    coin = {case(n).text: pick.random() < 0.5 for n in range(1500)}
    judge, _ = made(rule=lambda item: coin.get(item.text, False), logged=1500)
    borders = judge.train()
    assert (borders.yes_above, borders.no_below) == (None, None)
    with pytest.raises(RuntimeError):
        judge.go_live()
    # 2 % yes at random: "always no" errs rarely, and still must not pass
    rare = {case(n).text: pick.random() < 0.02 for n in range(1500)}
    judge, _ = made(rule=lambda item: rare.get(item.text, False), logged=1500)
    borders = judge.train()
    assert (borders.yes_above, borders.no_below) == (None, None)


def test_each_class_passes_on_its_own():
    pick = random.Random(4)
    noisy = {
        case(n).text: truth(case(n)) or pick.random() < 0.3 for n in range(2000)
    }  # "yes" is certain for marked cases, "no" is not for the others
    judge, _ = made(rule=lambda item: noisy[item.text], logged=2000)
    borders = judge.train()
    assert borders.yes_above is not None and borders.no_below is None


def test_copies_of_a_key_count_once_and_never_on_both_sides():
    judge, _ = made(logged=0)
    for number in range(2000):
        judge.add(Case(f"alpha order {number}", "a"), True, version="1")
        judge.add(Case(f"plain order {number}", "a"), False, version="1")
    borders = judge.train()
    # numbers do not make a new key: there are two keys, so nothing can be shown
    assert borders.held_out <= 2 and borders.yes_above is None and borders.no_below is None


def test_non_uniform_verdicts_never_choose_borders():
    judge, _ = made(logged=0)
    for number in range(600):
        judge.add(case(number), truth(case(number)), version="1", uniform=False)
    borders = judge.train()
    assert borders.held_out == 0 and borders.training > 0 and borders.yes_above is None


def test_growing_disagreement_stops_it_and_retraining_starts_in_shadow():
    judge, expert = made(check_share=0.2)
    judge.train()
    judge.go_live()
    ask(judge, FRESH[:100])
    expert.rule = lambda item: not truth(item)  # the rules changed and nobody said so
    ask(judge, FRESH[100:])
    assert True in judge.stopped or "a" in judge.stopped
    tail = ask(judge, [case(n) for n in range(7000, 7100)])
    assert sum(v.by == "learned" for v in tail) < 70
    judge.train()
    assert not judge.live and not judge.stopped


def test_new_rules_forget_everything_also_during_a_call():
    async def work():
        gate = asyncio.Event()

        async def slow(item):
            await gate.wait()
            return True

        judge = LearnedJudge(slow, version="1")
        judge.add(case(1), True, version="1")
        running = asyncio.create_task(judge.judge(case(2)))
        await asyncio.sleep(0)
        judge.new_rules("2")
        gate.set()
        answer = await asyncio.wait_for(running, 1)
        assert answer.version == "1"
        assert judge.train().training + judge.train().held_out == 0
        assert not judge.add(case(3), True, version="1")

    asyncio.run(work())
    judge, _ = made()
    judge.train()
    judge.go_live()
    judge.new_rules("2")
    assert judge.borders is None and not judge.live


def test_errors_of_the_expensive_judge_are_raised_and_not_logged():
    async def broken(item):
        raise OSError("down")

    judge = LearnedJudge(broken, version="1")
    with pytest.raises(OSError):
        ask(judge, [case(1)])
    assert judge.train().training == 0 and judge.counts.expensive == 0


def test_the_log_is_bounded():
    judge, _ = made(max_log=100, logged=500)
    borders = judge.train()
    assert borders.training + borders.held_out <= 100


def test_the_same_seed_gives_the_same_borders_and_checks():
    runs = []
    for _ in range(2):
        judge, _ = made()
        borders = judge.train()
        judge.go_live()
        runs.append((borders, [v.by for v in ask(judge, FRESH[:100])]))
    assert runs[0] == runs[1]


@pytest.mark.parametrize(
    "options",
    [
        {"max_error": 0},
        {"confidence": 1},
        {"held_out": 0},
        {"check_share": 0},
        {"window": 0},
        {"min_decided": 0},
    ],
)
def test_wrong_settings(options):
    with pytest.raises(ValueError):
        LearnedJudge(Expert(), version="1", **options)
