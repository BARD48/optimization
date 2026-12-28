import itertools

import pytest

from velopt.measurement.positive_control import ControlledProbe
from velopt.measurement.positive_control.baseline import search
from velopt.measurement.positive_control.benchmark import SUITE


class Place:
    """Things to search through. Planted ones carry a number, so that each is unique."""

    def __init__(self, *things):
        self.things = list(things)
        self.removed = []
        self._numbers = itertools.count()

    def plant(self):
        token = f"bad planted {next(self._numbers)}"
        self.things.append(token)
        return token

    def remove(self, token):
        self.things.remove(token)
        self.removed.append(token)

    def probe(self, search):
        return ControlledProbe(
            lambda: search(self.things),
            plant=self.plant,
            remove=self.remove,
            is_planted=lambda finding, token: finding == token,
        )


def working(things):
    return [thing for thing in things if thing.startswith("bad")]


def blind(things):
    return []


def test_nothing_found_counts_when_the_planted_case_was():
    place = Place("good", "fine")
    result = place.probe(working).run()
    assert result.valid and result.clean is True and result.findings == ()
    assert place.things == ["good", "fine"]  # as before


def test_a_blind_search_is_invalid_and_not_clean():
    place = Place("bad one")
    result = place.probe(blind).run()
    assert not result.valid and result.clean is None and "not found" in result.reason
    assert place.things == ["bad one"]
    assert search(lambda: blind(place.things)) == ((), True)  # what the usual way says


def test_the_planted_case_is_not_a_finding():
    place = Place("bad one", "good", "bad two")
    result = place.probe(working).run()
    assert result.valid and result.clean is False
    assert result.findings == ("bad one", "bad two") == search(lambda: working(place.things))[0]


def test_real_findings_of_a_search_that_missed_the_control_are_kept():
    place = Place("bad one")
    result = place.probe(lambda things: things[:1]).run()
    assert result.findings == ("bad one",) and not result.valid and result.clean is False


def test_a_failing_search_leaves_nothing_behind():
    place = Place("good")
    seen = []

    def broken(things):
        seen.extend(things)
        raise TimeoutError("too slow")

    with pytest.raises(TimeoutError):
        place.probe(broken).run()
    assert len(seen) == 2  # the control was there
    assert place.things == ["good"] and len(place.removed) == 1


def test_a_search_that_fails_while_it_is_read_leaves_nothing_behind():
    place = Place("good")

    def broken(things):
        yield things[-1]
        raise OSError("connection lost")

    with pytest.raises(OSError, match="lost"):
        place.probe(broken).run()
    assert place.things == ["good"]


def test_the_search_may_return_an_iterator_and_run_again():
    place = Place("bad one")
    probe = place.probe(lambda things: (thing for thing in things if thing.startswith("bad")))
    assert probe.run() == probe.run()
    assert place.removed == ["bad planted 0", "bad planted 1"]


def test_an_error_while_planting_or_removing_is_passed_on():
    def refuse(*_):
        raise PermissionError("no")

    searched = []
    not_planted = ControlledProbe(
        lambda: searched.append(1) or [],
        plant=refuse,
        remove=searched.append,
        is_planted=lambda a, b: True,
    )
    with pytest.raises(PermissionError):
        not_planted.run()
    assert searched == []
    not_removed = ControlledProbe(
        lambda: [1], plant=lambda: 1, remove=refuse, is_planted=lambda a, b: a == b
    )
    with pytest.raises(PermissionError):
        not_removed.run()


def test_a_planted_case_found_twice_is_no_finding():
    place = Place()
    result = place.probe(lambda things: working(things) * 2).run()
    assert result.clean is True


def test_the_benchmark_counts_false_good_news():
    jobs = SUITE.datasets["small"]()
    plain, controlled = (variant.run(jobs) for variant in SUITE.variants)
    assert SUITE.equivalent(plain, controlled)
    assert plain.falsely_clean > 0 and controlled.falsely_clean == 0
    assert not any("planted" in line for job in jobs for line in job.lines)
