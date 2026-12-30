import threading
from concurrent.futures import ThreadPoolExecutor

import pytest

from velopt.reliability.compatible_rollout import SchemaGate, SchemaTooOld, SchemaUnknown
from velopt.reliability.compatible_rollout.baseline import run_steps
from velopt.reliability.compatible_rollout.benchmark import SUITE


class World:
    def __init__(self, **versions):
        self.versions, self.now, self.reads = versions, 0.0, []
        self.gate = SchemaGate(self.read, needs=3, recheck=5, clock=lambda: self.now)

    def read(self, partition):
        self.reads.append(partition)
        version = self.versions[partition]
        if isinstance(version, Exception):
            raise version
        return version


@pytest.mark.parametrize("version", [3, 4])
def test_a_version_that_is_new_enough_is_read_once(version):
    world = World(a=version)
    for _ in range(5):
        world.gate.check("a")
        world.now += 100
    assert world.reads == ["a"]


def test_a_lagging_partition_does_not_refuse_the_others():
    world = World(a=3, b=2, c=3)
    world.gate.check("a")
    with pytest.raises(SchemaTooOld) as caught:
        world.gate.check("b")
    world.gate.check("c")
    assert (caught.value.partition, caught.value.found, caught.value.needed) == ("b", 2, 3)
    assert str(caught.value) == "partition 'b' has version 2, this code needs 3"


def test_an_old_version_is_asked_again_only_after_the_interval():
    world = World(a=1)
    for now in (0, 1, 4.9):
        world.now = now
        with pytest.raises(SchemaTooOld):
            world.gate.check("a")
    assert len(world.reads) == 1
    world.versions["a"] = 2  # halfway there
    world.now = 5
    with pytest.raises(SchemaTooOld, match="version 2"):
        world.gate.check("a")
    world.versions["a"] = 3
    world.now = 9.9
    with pytest.raises(SchemaTooOld):
        world.gate.check("a")
    world.now = 10
    world.gate.check("a")
    assert len(world.reads) == 3


def test_no_answer_is_not_an_old_version_and_is_not_remembered():
    world = World(a=TimeoutError("no answer"))
    for _ in range(3):
        with pytest.raises(SchemaUnknown) as caught:
            world.gate.check("a")
        assert isinstance(caught.value.__cause__, TimeoutError)
        assert not isinstance(caught.value, SchemaTooOld)
    assert len(world.reads) == 3
    world.versions["a"] = 3
    world.gate.check("a")


def test_an_outage_does_not_close_partitions_that_have_passed():
    world = World(a=3)
    world.gate.check("a")
    world.versions["a"] = OSError("gone")
    world.gate.check("a")


def test_an_outage_after_an_old_version_is_told_as_such():
    world = World(a=1)
    with pytest.raises(SchemaTooOld):
        world.gate.check("a")
    world.versions["a"], world.now = OSError("gone"), 5
    with pytest.raises(SchemaUnknown):
        world.gate.check("a")


def test_forget_asks_again():
    world = World(a=3)
    world.gate.check("a")
    world.gate.forget("a")
    world.gate.forget("never seen")
    world.versions["a"] = 2
    with pytest.raises(SchemaTooOld):
        world.gate.check("a")


def test_forget_during_a_read_does_not_keep_the_older_answer():
    reads = []

    def read(partition):
        reads.append(partition)
        if len(reads) == 1:
            gate.forget(partition)
        return 3

    gate = SchemaGate(read, needs=3)
    for _ in range(3):
        gate.check("a")
    assert len(reads) == 2


def test_many_first_requests_cause_one_read():
    barrier, reads = threading.Barrier(8), []

    def read(partition):
        reads.append(partition)
        return 3

    gate = SchemaGate(read, needs=3)

    def check(_):
        barrier.wait(10)
        for partition in "abcd":
            gate.check(partition)

    with ThreadPoolExecutor(8) as pool:
        list(pool.map(check, range(8), timeout=10))
    assert sorted(reads) == ["a", "b", "c", "d"]


def test_a_partition_that_answers_slowly_does_not_hold_up_another():
    asked, answer = threading.Event(), threading.Event()

    def read(partition):
        if partition == "slow":
            asked.set()
            assert answer.wait(10)
        return 3

    gate = SchemaGate(read, needs=3)
    with ThreadPoolExecutor(1) as pool:
        slow = pool.submit(gate.check, "slow")
        assert asked.wait(10)
        gate.check("fast")
        assert not slow.done()
        answer.set()
        assert slow.result(10) is None


def test_nothing_waits_in_memory_for_partitions_that_are_ready_or_unknown():
    world = World(a=3, b=OSError("gone"), c=1)
    for partition in "abc":
        try:
            world.gate.check(partition)
        except (SchemaTooOld, SchemaUnknown):
            continue
    assert list(world.gate._waiting) == ["c"]


def test_the_usual_way_leaves_half_of_the_work_done():
    done = []

    def missing():
        raise LookupError("no such column")

    with pytest.raises(LookupError):
        run_steps([lambda: done.append(1), missing, lambda: done.append(3)])
    assert done == [1]


def test_the_gate_serves_the_same_partitions_and_leaves_nothing_half_done():
    traffic = SUITE.datasets["small"]()
    late, eager, patient = (variant.run(traffic) for variant in SUITE.variants)
    assert late.served == eager.served and SUITE.equivalent(late, patient)
    assert late.half_done > 0 and eager.half_done == patient.half_done == 0
    assert patient.version_reads < eager.version_reads


def test_a_negative_interval_is_refused():
    with pytest.raises(ValueError, match="recheck"):
        SchemaGate(lambda partition: 1, needs=1, recheck=-1)
