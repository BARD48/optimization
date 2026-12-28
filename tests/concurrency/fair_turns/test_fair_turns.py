import random
from collections import OrderedDict

import pytest

from velopt.concurrency.fair_turns import FairQueue
from velopt.concurrency.fair_turns.baseline import FifoQueue


def drain(queue):
    return [queue.pop() for _ in range(len(queue))]


def test_tenants_take_turns_then_flows_then_first_in_first_out():
    queue = FairQueue()
    for item in ("a:x1", "a:x2", "a:x3", "a:y1", "b:z1", "b:z2", "c:z1"):
        tenant, rest = item.split(":")
        queue.push(item, tenant, rest[0])
    assert drain(queue) == ["a:x1", "b:z1", "c:z1", "a:y1", "b:z2", "a:x2", "a:x3"]


def test_one_tenant_and_one_flow_is_a_plain_queue():
    fair, plain = FairQueue(), FifoQueue()
    for number in range(100):
        fair.push(number, "only")
        plain.push(number, "only")
    assert drain(fair) == drain(plain) == list(range(100))


def test_random_load_against_a_simple_model():
    """The model looks for the tenant, and in it the flow, that was served longest ago."""
    pick, queue = random.Random(4), FairQueue()
    waiting, turn = OrderedDict(), 0  # tenant -> [last turn, {flow: [last turn, items]}]
    for number in range(5000):
        if pick.random() < 0.55:
            tenant, flow = pick.randrange(6), pick.randrange(3)
            turn += 1
            entry = waiting.setdefault(tenant, [turn, {}])
            entry[1].setdefault(flow, [turn, []])[1].append(number)
            queue.push(number, tenant, flow)
        elif waiting:
            tenant = min(waiting, key=lambda name: waiting[name][0])
            flows = waiting[tenant][1]
            flow = min(flows, key=lambda name: flows[name][0])
            assert queue.pop() == flows[flow][1].pop(0)
            turn += 1
            flows[flow][0] = waiting[tenant][0] = turn
            if not flows[flow][1]:
                del flows[flow]
            if not flows:
                del waiting[tenant]
        assert queue.tenants == len(waiting)
        assert len(queue) == sum(len(f[1]) for e in waiting.values() for f in e[1].values())


def test_the_wait_is_bounded_by_the_number_of_tenants():
    pick, queue = random.Random(5), FairQueue()
    for number in range(1000):
        queue.push(("busy", number), "busy", number % 7)
    ahead = {}  # tenant -> the most turns it may still have to wait
    for number in range(2000):
        tenant = f"quiet {pick.randrange(30)}"
        if pick.random() < 0.4 and tenant not in ahead:
            queue.push((tenant, number), tenant)
            ahead[tenant] = queue.tenants - 1
        served, _ = queue.pop()
        queue.push(("busy", number), "busy", pick.randrange(7))  # the busy one never stops
        ahead.pop(served, None)
        for waiting in ahead:
            ahead[waiting] -= 1
            assert ahead[waiting] >= 0, "waited longer than one turn of each other tenant"


def test_flows_of_a_tenant_do_not_give_it_more_turns():
    queue = FairQueue()
    for flow in range(50):
        queue.push("many", "many", flow)
        queue.push("one", "one")
    assert drain(queue) == ["many", "one"] * 50


def test_a_tenant_that_comes_back_waits_for_its_turn():
    queue = FairQueue()
    for tenant in "abc":
        queue.push(tenant, tenant)
    assert queue.pop() == "a"
    queue.push("a again", "a")
    assert drain(queue) == ["b", "c", "a again"]


def test_nothing_is_kept_of_tenants_that_are_done():
    queue = FairQueue()
    for number in range(1000):
        queue.push(number, f"tenant {number}", f"flow {number}")
        assert queue.pop() == number
    assert (queue.tenants, len(queue), len(queue._tenants)) == (0, 0, 0)
    with pytest.raises(IndexError, match="empty"):
        queue.pop()


def test_none_is_an_item_and_a_tenant():
    queue = FairQueue()
    queue.push(None, None)
    assert len(queue) == 1
    assert queue.pop() is None
