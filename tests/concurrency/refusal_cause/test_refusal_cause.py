import asyncio
import random
import threading
from contextlib import ExitStack

import pytest

from velopt.concurrency.refusal_cause import RefusalJudge


class Clock:
    def __init__(self):
        self.now = 0.0

    def __call__(self):
        return self.now


def together(judge, count):
    """``count`` calls at the same time, all answered."""
    with ExitStack() as stack:
        for call in [stack.enter_context(judge.watch()) for _ in range(count)]:
            call.answered()


def refusal_with(judge, count, stated=None):
    """The cause given to a call that is sent while ``count - 1`` others are under way."""
    with ExitStack() as stack:
        for _ in range(count - 1):
            stack.enter_context(judge.watch())
        return stack.enter_context(judge.watch()).refused(stated=stated)


def test_only_more_calls_than_proven_are_too_many():
    judge = RefusalJudge()
    assert judge.proven == 0 and refusal_with(judge, 1) == "parallel"
    together(judge, 6)
    assert judge.proven == 6
    assert [refusal_with(judge, count) for count in (1, 5, 6, 7, 20)] == [
        "rate",
        "rate",
        "rate",
        "parallel",
        "parallel",
    ]
    assert judge.proven == 6 and judge.under_way == 0


def test_calls_one_after_the_other_prove_nothing_about_parallel_ones():
    judge = RefusalJudge()
    for _ in range(50):
        together(judge, 1)
    assert judge.proven == 1 and refusal_with(judge, 2) == "parallel"


def test_what_the_service_states_wins_and_corrects_the_memory():
    judge = RefusalJudge()
    assert refusal_with(judge, 9, "rate") == "rate"
    together(judge, 3)
    together(judge, 8)
    assert refusal_with(judge, 5, "parallel") == "parallel"
    assert judge.proven == 0  # 8 were served, but the service says that 5 are too many now
    with pytest.raises(ValueError, match="stated"):
        refusal_with(judge, 1, "weather")


def test_a_proof_grows_old_and_a_smaller_newer_one_stays():
    clock = Clock()
    judge = RefusalJudge(remember=100, clock=clock)
    together(judge, 8)
    clock.now = 60
    together(judge, 3)
    assert judge.proven == 8
    clock.now = 100
    assert judge.proven == 8
    clock.now = 101
    assert judge.proven == 3 and refusal_with(judge, 4) == "parallel"
    clock.now = 161
    assert judge.proven == 0


def test_the_calls_beside_a_refused_one_still_prove_their_number():
    judge = RefusalJudge()
    with ExitStack() as stack:
        calls = [stack.enter_context(judge.watch()) for _ in range(5)]
        assert calls[2].refused() == "parallel"
        assert judge.under_way == 4
        for call in calls[:2] + calls[3:]:
            assert judge.proven < 4
            call.answered()
    assert judge.proven == 4


def test_a_long_answer_counts_as_taken_from_its_beginning():
    judge = RefusalJudge()
    with judge.watch() as long:
        long.answered()
        together(judge, 3)
        assert judge.proven == 4 and judge.under_way == 1
        assert refusal_with(judge, 3) == "rate"  # 4 with the long one


def literal(events):
    """The definition word for word: for each moment, was every call under way taken in the end?"""
    fate = {number: what for what, number in events if what in ("answered", "refused", "lost")}
    under_way, best = set(), 0
    for what, number in events:
        if what == "sent":
            under_way.add(number)
        elif what in ("refused", "lost", "ended"):
            under_way.discard(number)
        if all(fate.get(member) == "answered" for member in under_way):
            best = max(best, len(under_way))
    return best


@pytest.mark.parametrize("seed", range(40))
def test_the_proven_number_is_what_the_definition_says(seed):
    pick = random.Random(seed)
    judge, events, blocks, number = RefusalJudge(), [], {}, 0
    good = pick.choice([0.5, 0.8, 0.97])
    for step in range(400):
        waiting = [n for n, (_, call, done) in blocks.items() if not done]
        done = [n for n, (_, call, done) in blocks.items() if done]
        choice = pick.random()
        if step < 330 and (choice < 0.45 or not blocks):
            number += 1
            block = judge.watch()
            blocks[number] = [block, block.__enter__(), False]
            events.append(("sent", number))
        elif waiting and (choice < 0.8 or not done):
            chosen = pick.choice(waiting)
            fate = pick.random()
            if fate < good:
                blocks[chosen][1].answered()
                blocks[chosen][2] = True
                events.append(("answered", chosen))
            else:
                if fate < (1 + good) / 2:
                    blocks[chosen][1].refused()
                    events.append(("refused", chosen))
                else:
                    events.append(("lost", chosen))
                blocks.pop(chosen)[0].__exit__(None, None, None)
        elif done:
            chosen = pick.choice(done)
            blocks.pop(chosen)[0].__exit__(None, None, None)
            events.append(("ended", chosen))
        assert judge.under_way == len(blocks)
    for chosen, (block, _, done) in blocks.items():
        events.append(("ended" if done else "lost", chosen))
        block.__exit__(None, None, None)
    assert judge.proven == literal(events)


def test_errors_and_cancellation_prove_nothing_and_leave_nothing():
    async def main():
        judge, arrived = RefusalJudge(), asyncio.Event()

        async def call(kind):
            with judge.watch() as watched:
                if judge.under_way == 6:
                    arrived.set()
                await arrived.wait()
                if kind == "error":
                    raise ConnectionError
                if kind == "hang":
                    await asyncio.Event().wait()
                watched.answered()

        kinds = ["fine", "error", "hang", "fine", "fine", "fine"]
        tasks = [asyncio.create_task(call(kind)) for kind in kinds]
        await asyncio.wait_for(arrived.wait(), 5)
        await asyncio.wait(
            [task for task, kind in zip(tasks, kinds, strict=True) if kind != "hang"]
        )
        assert judge.under_way == 1
        tasks[2].cancel()
        results = await asyncio.gather(*tasks, return_exceptions=True)
        assert sum(result is None for result in results) == 4
        assert judge.under_way == 0 and judge.proven < 6

    asyncio.run(main())


def test_one_report_for_each_call():
    judge = RefusalJudge()
    with judge.watch() as call:
        call.answered()
        for report in (call.answered, call.refused):
            with pytest.raises(RuntimeError, match="already"):
                report()
    with judge.watch() as late:
        assert late.together == 1
    with pytest.raises(RuntimeError, match="ended"):
        late.answered()
    assert judge.proven == 1


def test_memory_is_bounded_by_the_parallel_calls():
    clock = Clock()
    judge = RefusalJudge(clock=clock)
    with judge.watch():  # never reported: no group is ever complete
        for count in range(5000):
            clock.now += 1
            together(judge, 1 + count % 7)
        assert len(judge._groups) <= 8 and len(judge._proofs) <= 8
    assert not judge._groups and not judge._undecided and not judge._under_way


def test_many_threads():
    judge, start = RefusalJudge(), threading.Barrier(8)

    def work(seed):
        pick = random.Random(seed)
        start.wait(5)
        for _ in range(500):
            with judge.watch() as call:
                if pick.random() < 0.9:
                    call.answered()
                else:
                    call.refused()

    threads = [threading.Thread(target=work, args=(seed,)) for seed in range(8)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(10)
        assert not thread.is_alive()
    assert judge.under_way == 0 and 1 <= judge.proven <= 8


@pytest.mark.parametrize("remember", [0, -1, float("nan")])
def test_wrong_arguments(remember):
    with pytest.raises(ValueError, match="remember"):
        RefusalJudge(remember=remember)
