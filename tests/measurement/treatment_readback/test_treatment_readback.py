import math

import pytest

from velopt.measurement.treatment_readback import verified_arm
from velopt.measurement.treatment_readback.baseline import trusted_arm
from velopt.measurement.treatment_readback.benchmark import SUITE


class Server:
    def __init__(self, value=1, most=100):
        self.value, self.most = value, most

    def configure(self, value):
        self.value = min(value, self.most)

    def read(self):
        return self.value


def test_an_arm_that_keeps_its_setting_is_valid():
    server = Server()
    with verified_arm(7, server.read, apply=server.configure) as arm:
        assert arm.valid is None  # not over yet
        assert arm.check() and arm.check()
    assert arm.valid is True and arm.problems == [] and arm.checks == 2


def test_an_ignored_or_capped_setting_is_found_at_once():
    server = Server(value=1, most=16)
    with verified_arm(5, server.read) as ignored:
        assert ignored.valid is False
    with verified_arm(64, server.read, apply=server.configure) as capped:
        assert capped.valid is False and not capped.check()
    assert capped.problems[0] == "start: 16 in effect instead of 64"


def test_a_change_in_the_middle_is_found_also_if_it_is_undone():
    server = Server()
    with verified_arm(7, server.read, apply=server.configure) as arm:
        assert arm.check()
        server.value = 3
        assert not arm.check()
        server.value = 7
        assert arm.check()
    assert arm.valid is False
    assert arm.problems == ["check 2: 3 in effect instead of 7"]


def test_a_change_after_the_last_check_is_found_at_the_end():
    server = Server()
    with verified_arm(7, server.read, apply=server.configure) as arm:
        arm.check()
        server.value = 8
    assert arm.valid is False and arm.problems[0].startswith("end:")


@pytest.mark.parametrize("failing", ["start", "during", "end"])
def test_a_failed_reading_makes_the_arm_void(failing):
    broken = failing == "start"

    def read():
        if broken:
            raise ConnectionError("gone")
        return 7

    with verified_arm(7, read) as arm:
        broken = failing == "during"
        assert arm.check() is not broken
        broken = failing == "end"
    assert arm.valid is False and len(arm.problems) == 1
    assert "ConnectionError: gone" in arm.problems[0]


def test_an_arm_nobody_looked_at_is_void():
    with verified_arm(1, lambda: 1) as arm:
        pass
    assert arm.valid is False and "checked 0 times" in arm.problems[0]
    with verified_arm(1, lambda: 1, min_checks=0) as arm:
        pass
    assert arm.valid is True


def test_an_exception_passes_through_and_the_arm_is_void():
    arm = verified_arm(1, lambda: 1)
    with pytest.raises(KeyError), arm:
        arm.check()
        raise KeyError("x")
    assert arm.valid is False and arm.problems == ["the block ended with KeyError"]


def test_a_setting_that_cannot_be_applied_stops_the_arm():
    def apply(value):
        raise PermissionError("no")

    entered = False
    with pytest.raises(PermissionError), verified_arm(1, lambda: 1, apply=apply):
        entered = True
    assert not entered


def test_the_same_arm_can_be_repeated():
    server = Server()
    arm = verified_arm(2, server.read)
    with arm:
        arm.check()
    server.value = 2
    with arm:
        arm.check()
    assert arm.valid is True and arm.checks == 1


def test_own_comparison_and_none_as_a_value():
    with verified_arm(0.5, lambda: 0.5 + 1e-12, same=math.isclose) as arm:
        arm.check()
    assert arm.valid is True
    with verified_arm(None, lambda: 0) as arm:
        arm.check()
    assert arm.valid is False


def test_the_list_of_problems_stays_short():
    with verified_arm(1, lambda: 2) as arm:
        for _ in range(1000):
            arm.check()
    assert len(arm.problems) == 20 and arm.checks == 1000


def test_a_negative_number_of_checks_is_refused():
    with pytest.raises(ValueError, match="min_checks"):
        verified_arm(1, lambda: 1, min_checks=-1)


def test_the_usual_way_accepts_what_the_benchmark_planted():
    server = Server(most=16)
    with trusted_arm(64, server.configure):
        pass
    assert server.value == 16  # and nobody noticed
    arms = SUITE.datasets["small"]()
    trusted, verified = (variant.run(arms) for variant in SUITE.variants)
    assert SUITE.equivalent(trusted, verified)
    assert trusted.faulty == 100 and verified.faulty == 0
