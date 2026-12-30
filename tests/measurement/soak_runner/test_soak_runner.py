import json

import pytest

from velopt.measurement.soak_runner import SoakPhase, baseline, read_soak, run_soak


class World:
    """A clock that moves by steps and sleeps, and a figure to watch."""

    def __init__(self, step_seconds=1.0):
        self.now, self.done, self.slept, self.step_seconds = 1000.0, 0, [], step_seconds

    def clock(self):
        return self.now

    def sleep(self, seconds):
        assert seconds > 0
        self.slept.append(seconds)
        self.now += seconds

    def step(self):
        self.now += self.step_seconds
        self.done += 1

    def sample(self):
        return {"done": self.done, "unknown": None}

    def run(self, path, phases=None, **options):
        phases = phases or [SoakPhase("load", 30, self.step), SoakPhase("rest", 20)]
        options = {"every": 10, "clock": self.clock, "sleep": self.sleep, **options}
        return run_soak(phases, self.sample, path, **options)


@pytest.fixture
def path(tmp_path):
    return tmp_path / "soak.jsonl"


def test_phases_run_in_order_and_samples_lie_on_a_grid(path):
    world = World()
    summary = world.run(path)
    assert summary.outcome == "completed" and summary.reason == ""
    assert [(s["at"], s["phase"]) for s in summary.samples] == [
        (0, "load"),
        (10, "load"),
        (20, "load"),
        (30, "rest"),
        (40, "rest"),
        (50, "rest"),
    ]
    assert summary.steps == world.done == 30 and summary.seconds == 50
    assert world.slept == [10, 10]
    assert summary.series("done", phase="rest") == [(30, 30), (40, 30), (50, 30)]
    assert summary.series("unknown")[0] == (0, None)
    assert summary == read_soak(path)


def test_a_slow_step_delays_a_sample_but_not_the_grid(path):
    world = World(step_seconds=7)
    summary = world.run(path, [SoakPhase("load", 60, world.step)])
    assert [s["at"] for s in summary.samples] == [0, 14, 21, 35, 42, 56, 63]


def test_a_very_slow_step_does_not_cause_a_burst(path):
    world = World(step_seconds=35)
    summary = world.run(path, [SoakPhase("load", 70, world.step)])
    assert [s["at"] for s in summary.samples] == [0, 35, 70]


def test_a_step_longer_than_the_next_phase_skips_it(path):
    world = World(step_seconds=60)
    phases = [SoakPhase("load", 30, world.step), SoakPhase("rest", 20), SoakPhase("end", 20)]
    summary = world.run(path, phases)
    assert summary.series("done", phase="rest") == [] and summary.outcome == "completed"
    assert summary.series("done", phase="end") == [(60, 1), (70, 1)]


@pytest.mark.parametrize("error", [ConnectionError("gone"), KeyboardInterrupt()])
def test_samples_survive_a_failure(path, error):
    world = World()

    def step():
        world.step()
        if world.done == 25:
            raise error

    with pytest.raises(type(error)):
        world.run(path, [SoakPhase("load", 100, step)])
    left = read_soak(path)
    assert left.outcome == "failed" and left.reason.startswith(type(error).__name__)
    assert [s["at"] for s in left.samples] == [0, 10, 20]
    assert left.steps == 24


def test_every_sample_is_on_disk_when_the_next_step_runs(path):
    world, seen = World(), []

    def step():
        world.step()
        seen.append(len(read_soak(path).samples))
        assert read_soak(path).outcome == "unfinished"

    world.run(path, [SoakPhase("load", 25, step)])
    assert seen == [1] * 10 + [2] * 10 + [3] * 5


def test_a_stop_rule_ends_the_run_with_its_reason(path):
    world = World()

    def too_many(values):
        return f"{values['done']} are too many" if values["done"] >= 20 else None

    summary = world.run(path, stop_rules=[lambda values: None, too_many])
    assert (summary.outcome, summary.reason) == ("stopped", "20 are too many")
    assert summary.seconds == 20 and world.done == 20


def test_a_failing_sampler_is_an_outcome_too(path):
    world = World()
    world.sample = lambda: {}["missing"]
    with pytest.raises(KeyError):
        world.run(path)
    assert read_soak(path).outcome == "failed" and read_soak(path).samples == ()


def test_a_broken_run_goes_on_where_it_ended(path):
    world, broken = World(), []

    def step():
        world.step()
        if world.done == 15 and not broken:
            broken.append(1)
            raise ConnectionError

    phases = [SoakPhase("load", 30, step), SoakPhase("rest", 20)]
    with pytest.raises(ConnectionError):
        world.run(path, phases)
    world.now += 5000  # the pause does not count
    summary = world.run(path, phases, resume=True)
    assert summary.outcome == "completed"
    assert summary.seconds == pytest.approx(50, abs=1)
    ats = [s["at"] for s in summary.samples]
    assert ats == sorted(ats) and ats[0] == 0
    assert summary.samples[-1]["phase"] == "rest"
    assert summary.steps == 14 + 16


def test_a_half_line_is_ignored_and_removed_before_going_on(path):
    world = World()
    world.run(path, [SoakPhase("load", 20, world.step)])
    lines = path.read_text().splitlines(keepends=True)
    path.write_bytes("".join(lines[:2]).encode() + b'{"at": 17.0, "pha')
    assert read_soak(path).outcome == "unfinished" and len(read_soak(path).samples) == 2
    summary = world.run(path, [SoakPhase("load", 20, world.step)], resume=True)
    assert summary.outcome == "completed"
    assert all(json.loads(line) for line in path.read_text().splitlines())


def test_a_completed_run_is_not_repeated(path):
    world = World()
    first = world.run(path)
    done, text = world.done, path.read_text()
    assert world.run(path, resume=True) == first
    assert world.done == done and path.read_text() == text


def test_resuming_without_a_file_begins(path):
    assert World().run(path, resume=True).outcome == "completed"


def test_an_existing_file_is_never_overwritten(path):
    path.write_text("precious")
    world = World()
    with pytest.raises(FileExistsError):
        world.run(path)
    assert path.read_text() == "precious" and world.done == 0


def test_a_damaged_line_in_the_middle_is_an_error(path):
    path.write_text('{"at": 0, "steps": 0, "values": {}}\n{"at": \n{"at": 1}\n')
    with pytest.raises(ValueError):
        read_soak(path)


def test_an_empty_file_is_an_unfinished_run(path):
    path.write_text("")
    assert read_soak(path).outcome == "unfinished" and read_soak(path).seconds == 0


def test_the_real_clock_works_too(path):
    done = []
    summary = run_soak(
        [SoakPhase("load", 0.05, lambda: done.append(1)), SoakPhase("rest", 0.05)],
        lambda: {"done": len(done)},
        path,
        every=0.02,
    )
    assert summary.outcome == "completed" and summary.seconds >= 0.1
    assert summary.steps == len(done) and len(summary.samples) >= 3


@pytest.mark.parametrize(
    ("phases", "options"),
    [([], {}), ([SoakPhase("x", 0)], {}), ([SoakPhase("x", 1)], {"every": 0})],
)
def test_wrong_arguments_are_refused_before_a_file_exists(path, phases, options):
    with pytest.raises(ValueError):
        run_soak(phases, dict, path, **options)
    assert not path.exists()


def test_the_baseline_gives_the_same_samples_and_loses_them_on_failure(path, tmp_path):
    world = World()
    samples = baseline.run_soak(30, world.step, world.sample, path, every=10, clock=world.clock)
    assert [s["at"] for s in samples] == [0, 10, 20, 30]
    lost = tmp_path / "lost"

    def step():
        world.step()
        raise ConnectionError

    with pytest.raises(ConnectionError):
        baseline.run_soak(30, step, world.sample, lost, clock=world.clock)
    assert not lost.exists()
