import json
import math

import pytest

from velopt.measurement.replay_stages import StageRecorder
from velopt.measurement.replay_stages.baseline import Rerun
from velopt.measurement.replay_stages.benchmark import SUITE


class Stage:
    """Counts its calls and never answers the same twice, like a stage with noise."""

    def __init__(self):
        self.calls = []

    def __call__(self, item):
        self.calls.append(item)
        return {"item": item, "call": len(self.calls)}


def test_the_stage_runs_once_for_all_variants(tmp_path):
    stage, recorder = Stage(), StageRecorder(tmp_path)
    first = recorder.outputs("search", "1", ["a", "b"], stage)
    for _ in range(5):
        assert recorder.outputs("search", "1", ["a", "b"], stage) == first
    assert stage.calls == ["a", "b"]
    assert (recorder.computed, recorder.replayed, recorder.damaged) == (2, 10, 0)
    # another process, later
    assert StageRecorder(tmp_path).outputs("search", "1", ["a", "b"], stage) == first
    assert len(stage.calls) == 2


@pytest.mark.parametrize(
    ("stage_name", "version", "inputs"),
    [
        ("search", "2", ["a", "b"]),
        ("other", "1", ["a", "b"]),
        ("search", "1", ["a", "c"]),
        ("search", "1", ["b", "a"]),
        ("search", "1", ["a"]),
        ("search", "1", ["a", "b", "b"]),
        ("search", "1", [["a", "b"]]),
    ],
)
def test_any_change_gets_a_new_recording(tmp_path, stage_name, version, inputs):
    stage, recorder = Stage(), StageRecorder(tmp_path)
    recorder.outputs("search", "1", ["a", "b"], stage)
    recorder.outputs(stage_name, version, inputs, stage)
    assert len(stage.calls) == 2 + len(inputs) and recorder.replayed == 0


def test_a_changed_early_stage_changes_everything_behind_it(tmp_path):
    recorder = StageRecorder(tmp_path)
    late = Stage()

    def pipeline(version, factor):
        numbers = recorder.outputs("early", version, [1, 2], lambda n: n * factor)
        return recorder.outputs("late", "1", numbers, late)

    pipeline("1", 10)
    pipeline("1", 10)
    assert late.calls == [10, 20]
    pipeline("2", 30)
    assert late.calls == [10, 20, 30, 60]
    pipeline("3", 10)  # a new version with the old outputs: nothing to do behind it
    assert len(late.calls) == 4


def test_every_way_to_cut_a_file_is_noticed(tmp_path):
    stage, recorder = Stage(), StageRecorder(tmp_path)
    recorder.outputs("s", "1", ["a", "b", "c"], stage)
    path = recorder.path("s", "1", ["a", "b", "c"])
    whole = path.read_bytes()
    lines = whole.splitlines(keepends=True)
    cuts = [whole[:n] for n in range(0, len(whole) - 1, 7)]
    cuts += [b"".join(lines[:n]) for n in range(len(lines))]
    cuts += [b"".join(lines[1:]), whole.replace(b'"b"', b'"x"'), b"\n", lines[-1]]
    for number, cut in enumerate(cuts, 1):
        path.write_bytes(cut)
        again = recorder.outputs("s", "1", ["a", "b", "c"], stage)
        assert [output["item"] for output in again] == ["a", "b", "c"]
        assert recorder.damaged == number
    assert recorder.replayed == 0


def test_equal_content_gives_equal_files(tmp_path):
    names = []
    for folder, order in (("one", 1), ("two", -1)):
        recorder = StageRecorder(tmp_path / folder)
        item = dict([("x", 1), ("é", [1.5, None])][::order])
        recorder.outputs("s", "1", [item], lambda value, order=order: dict([*value.items()]))
        (path,) = (tmp_path / folder).iterdir()
        names.append((path.name, path.read_bytes()))
    assert names[0] == names[1]


def test_the_first_run_returns_what_replays_return(tmp_path):
    recorder = StageRecorder(tmp_path)
    for _ in range(2):
        assert recorder.outputs("s", "1", [3], lambda n: (n, {1: "x"})) == [[3, {"1": "x"}]]


def test_nothing_is_recorded_when_a_stage_fails(tmp_path):
    recorder = StageRecorder(tmp_path)

    def failing(item):
        if item == 2:
            raise ConnectionError("gone")
        return item

    with pytest.raises(ConnectionError):
        recorder.outputs("s", "1", [1, 2, 3], failing)
    assert list(tmp_path.iterdir()) == [] and recorder.computed == 0
    assert recorder.outputs("s", "1", [1, 2, 3], lambda n: n) == [1, 2, 3]


def test_a_failed_write_leaves_nothing_behind(tmp_path, monkeypatch):
    recorder = StageRecorder(tmp_path)

    def refuse(*_):
        raise PermissionError("in use")

    monkeypatch.setattr("os.replace", refuse)
    with pytest.raises(PermissionError):
        recorder.outputs("s", "1", [1], lambda n: n)
    assert list(tmp_path.iterdir()) == []


def test_empty_inputs_and_strange_text(tmp_path):
    recorder = StageRecorder(tmp_path)
    assert recorder.outputs("s", "1", [], Stage()) == []
    assert recorder.outputs("s", "1", [], Stage()) == []
    text = "line\nbreak \u2028 \x85 \r end"
    for _ in range(2):
        assert recorder.outputs("s", "2", [text], lambda t: t) == [text]
    assert recorder.damaged == 0


@pytest.mark.parametrize(("value", "error"), [(math.nan, ValueError), (b"x", TypeError)])
def test_values_that_json_cannot_hold_are_refused(tmp_path, value, error):
    recorder = StageRecorder(tmp_path)
    with pytest.raises(error):
        recorder.outputs("s", "1", [1], lambda _: value)
    with pytest.raises(error):
        recorder.outputs("s", "1", [value], lambda _: 1)
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize("name", ["", "../up", "a b", "a/b"])
def test_a_stage_name_must_make_a_file_name(tmp_path, name):
    with pytest.raises(ValueError, match="stage name"):
        StageRecorder(tmp_path).outputs(name, "1", [], Stage())


def test_scores_can_be_computed_again_from_raw_outputs(tmp_path):
    recorder = StageRecorder(tmp_path)
    recorder.outputs("answer", "1", ["q"], lambda q: {"text": "forty two"})
    path = recorder.path("answer", "1", ["q"])
    assert json.loads(path.read_text(encoding="utf-8").splitlines()[0]) == {"text": "forty two"}


def test_the_usual_way_computes_everything_each_time():
    stage, rerun = Stage(), Rerun()
    for _ in range(3):
        rerun.outputs("s", "1", ["a"], stage)
    assert rerun.computed == 3
    plan = SUITE.datasets["small"]()
    whole, recorded = (variant.run(plan) for variant in SUITE.variants)
    assert SUITE.equivalent(whole, recorded)
    assert (whole.searches, recorded.searches) == (40, 10)
