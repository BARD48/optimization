import asyncio
import random

import pytest

from velopt.concurrency.promote_awaited import PromotingQueue
from velopt.concurrency.promote_awaited.baseline import UniqueQueue


def drain(queue):
    keys = []
    while len(queue):
        key, _ = queue.pop()
        queue.done(key)
        keys.append(key)
    return keys


def test_without_waiters_it_is_a_unique_queue():
    queue, plain = PromotingQueue(), UniqueQueue()
    pick = random.Random(1)
    for key in pick.choices(range(300), k=1000):
        assert queue.add(key, key) == plain.add(key, key)
    assert len(queue) == len(plain)
    assert drain(queue) == drain(plain)


def test_an_awaited_entry_moves_forward_and_the_others_keep_their_order():
    queue = PromotingQueue()
    for key in "abcdef":
        assert queue.add(key, key.upper()) == "added"
    assert queue.add("e", "ignored", awaited=True) == "promoted"
    assert queue.add("c", "ignored", awaited=True) == "promoted"
    assert queue.add("new", "NEW", awaited=True) == "added"
    assert queue.add("e", "ignored", awaited=True) == "waiting"  # already in front: no jump
    assert queue.add("c", "ignored") == "waiting"  # and never back
    assert len(queue) == 7
    entries = [queue.pop() for _ in range(7)]
    assert entries == [(k, k.upper()) for k in ("e", "c", "new", "a", "b", "d", "f")]


def test_a_key_runs_once_however_often_it_is_asked_for():
    queue = PromotingQueue()
    queue.add("key", 1)
    assert queue.pop() == ("key", 1)
    for awaited in (False, True):
        assert queue.add("key", 2, awaited=awaited) == "running"
    assert len(queue) == 0
    queue.done("key")
    assert queue.add("key", 3) == "added"
    assert queue.pop() == ("key", 3)


def test_random_load_against_a_simple_model():
    pick, queue = random.Random(2), PromotingQueue()
    model, running = {}, set()  # key -> (class, moment, item)
    for moment in range(5000):
        action = pick.random()
        if action < 0.6:
            key, awaited = pick.randrange(200), pick.random() < 0.2
            answer = queue.add(key, moment, awaited=awaited)
            if key in running:
                assert answer == "running"
            elif key not in model:
                assert answer == "added"
                model[key] = (not awaited, moment, moment)
            elif awaited and model[key][0]:
                assert answer == "promoted"
                model[key] = (False, moment, model[key][2])
            else:
                assert answer == "waiting"
        elif action < 0.8 and model:
            key = min(model, key=lambda k: model[k][:2])
            assert queue.pop() == (key, model.pop(key)[2])
            running.add(key)
        elif running:
            key = pick.choice(sorted(running))
            running.remove(key)
            queue.done(key)
        assert len(queue) == len(model)
    assert queue._running == running


def test_several_waiters_share_one_run():
    async def main():
        queue, results, runs = PromotingQueue(), {}, []

        async def ask(key):
            result = results.setdefault(key, asyncio.get_running_loop().create_future())
            queue.add(key, key, awaited=True)
            return await result

        async def worker():
            while len(queue):
                key, item = queue.pop()
                runs.append(key)
                await asyncio.sleep(0)
                queue.done(key)
                if key in results:
                    results[key].set_result(item * 2)

        for key in range(50):
            queue.add(key, key)
        waiters = [asyncio.create_task(ask(40)) for _ in range(5)]
        await asyncio.sleep(0)
        await asyncio.gather(worker(), worker())
        assert [await waiter for waiter in waiters] == [80] * 5
        assert runs[0] == 40
        assert sorted(runs) == list(range(50))

    asyncio.run(asyncio.wait_for(main(), 5))


def test_nothing_is_kept_of_finished_keys():
    queue = PromotingQueue()
    for key in range(1000):
        queue.add(key, None, awaited=key % 2 == 0)
        drain(queue)
    assert (len(queue._awaited), len(queue._bulk), len(queue._running)) == (0, 0, 0)


def test_wrong_use_is_refused():
    queue = PromotingQueue()
    with pytest.raises(IndexError, match="empty"):
        queue.pop()
    queue.add("key", None)
    with pytest.raises(ValueError, match="not running"):
        queue.done("key")
