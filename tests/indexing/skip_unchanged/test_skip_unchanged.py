import contextlib
import os
import random

import pytest

from velopt.indexing.skip_unchanged import Manifest, baseline, optimized


class Output:
    """The place results go to. Fails or stops at the calls it is told to."""

    def __init__(self):
        self.items = {}
        self.calls = []
        self.broken = set()
        self.stop_at = None

    def _step(self, call):
        if self.stop_at is not None and len(self.calls) == self.stop_at:
            raise KeyboardInterrupt
        self.calls.append(call)

    def process(self, key, content):
        self._step(("process", key))
        if key in self.broken:
            self.items[key] = "half done"
            raise ValueError(f"cannot process {key}")
        self.items[key] = content.decode()

    def discard(self, key):
        self._step(("discard", key))
        self.items.pop(key, None)

    def clear(self):
        self.items.clear()

    def run(self, path, inputs, version="1"):
        self.calls.clear()
        return Manifest(path, version).run(inputs, self.process, self.discard, self.clear)


def full_run(inputs):
    output = Output()
    baseline.run_all(inputs, output.process, output.clear)
    return output.items


@pytest.fixture
def path(tmp_path):
    return tmp_path / "manifest"


def test_only_differences_are_processed(path):
    output = Output()
    first = output.run(path, {"a": b"1", "b": b"2", "c": b"3"})
    assert first.full and first.added == ["a", "b", "c"]
    inputs = {"a": b"1", "b": b"22", "d": b"4"}
    second = output.run(path, inputs)
    assert (second.added, second.changed, second.removed) == (["d"], ["b"], ["c"])
    assert second.unchanged == 1 and not second.full and not second.failed
    assert output.calls == [("discard", "c"), ("process", "d"), ("process", "b")]
    assert output.items == full_run(inputs)


def test_nothing_is_called_or_written_when_nothing_changed(path, monkeypatch):
    output = Output()
    inputs = {"a": b"1", "b": b""}
    output.run(path, inputs)
    monkeypatch.setattr(os, "replace", lambda *_: pytest.fail("the manifest was written"))
    report = output.run(path, inputs)
    assert report.unchanged == 2 and output.calls == []


def test_another_version_processes_everything_and_still_discards(path):
    output = Output()
    output.run(path, {"a": b"1", "b": b"2"})
    report = output.run(path, {"a": b"1"}, version="2")
    assert report.changed == ["a"] and report.removed == ["b"]
    assert output.items == {"a": "1"}


def test_version_and_content_cannot_be_mistaken_for_each_other(path):
    output = Output()
    output.run(path, {"a": b"xy"}, version="1")
    assert output.run(path, {"a": b"y"}, version="1x").changed == ["a"]


def test_a_failure_is_reported_and_tried_again(path):
    output = Output()
    output.run(path, {"a": b"1", "b": b"2"})
    output.broken = {"b"}
    inputs = {"a": b"11", "b": b"22", "c": b"3"}
    report = output.run(path, inputs)
    assert list(report.failed) == ["b"] and isinstance(report.failed["b"], ValueError)
    assert output.items["a"] == "11" and output.items["c"] == "3"
    # Back to the content that once succeeded: its output is spoiled, so it is not "unchanged".
    output.broken = set()
    assert output.run(path, {**inputs, "b": b"2"}).changed == ["b"]
    assert output.items == full_run({**inputs, "b": b"2"})


def test_a_failed_removal_is_tried_again(path):
    output = Output()
    output.run(path, {"a": b"1"})

    def refuse(key):
        raise OSError("in use")

    report = Manifest(path, "1").run({}, output.process, refuse, output.clear)
    assert report.removed == ["a"] and list(report.failed) == ["a"]
    assert output.run(path, {}).removed == ["a"] and output.items == {}


@pytest.mark.parametrize("damage", ["missing", "empty", "cut", "bit", "other"])
def test_a_damaged_manifest_means_a_full_run_into_an_empty_output(path, damage):
    output = Output()
    output.run(path, {"a": b"1", "gone": b"2"})
    data = path.read_bytes()
    if damage == "missing":
        path.unlink()
    else:
        broken = {"empty": b"", "cut": data[:-4], "other": b'{"a": 1}'}
        path.write_bytes(broken.get(damage, data[:-6] + bytes([data[-6] ^ 1]) + data[-5:]))
    report = output.run(path, {"a": b"1"})
    assert report.full and report.added == ["a"]
    assert output.items == {"a": "1"}


def test_random_runs_with_failures_and_interruptions_end_like_a_full_run(path, monkeypatch):
    monkeypatch.setattr(optimized.os, "fsync", lambda _: None)  # this test pulls no plug
    pick = random.Random(11)
    output = Output()
    keys = "abcdefg"
    for _ in range(30):
        inputs = {key: pick.choice([b"1", b"2", b"3"]) for key in keys if pick.random() < 0.7}
        output.broken = {key for key in keys if pick.random() < 0.15}
        output.stop_at = pick.randrange(6) if pick.random() < 0.4 else None
        with contextlib.suppress(KeyboardInterrupt):
            output.run(path, inputs)
        if pick.random() < 0.5:
            output.broken, output.stop_at = set(), None
            assert not output.run(path, inputs).failed
            assert output.items == full_run(inputs)


def test_a_crash_that_saves_nothing_more_leaves_doubt(path, monkeypatch):
    """The process dies in the middle: even the closing save does not happen."""
    output = Output()
    output.run(path, {"a": b"1", "gone": b"2"})
    save, saves = Manifest._save, []

    def first_save_only(self, known):
        if saves:
            raise KeyboardInterrupt
        saves.append(1)
        save(self, known)

    monkeypatch.setattr(Manifest, "_save", first_save_only)
    with pytest.raises(KeyboardInterrupt):
        output.run(path, {"a": b"2", "new": b"3"})
    monkeypatch.setattr(Manifest, "_save", save)
    # "a" returns to its old content and "new" vanishes again.
    inputs = {"a": b"1", "gone": b"2"}
    output.run(path, inputs)
    assert output.items == full_run(inputs)


def test_a_failing_disk_keeps_the_old_manifest_and_leaves_no_file(path, monkeypatch):
    output = Output()
    output.run(path, {"a": b"1"})
    before = path.read_bytes()

    def full(*_):
        raise OSError("disk full")

    monkeypatch.setattr(optimized.os, "fsync", full)
    with pytest.raises(OSError, match="disk full"):
        output.run(path, {"a": b"2"})
    assert output.calls == []
    assert path.read_bytes() == before
    assert os.listdir(path.parent) == ["manifest"]


def test_a_lazy_mapping_remembers_what_was_really_processed(path):
    class Moving(dict):
        """A file that changes between the comparison and the processing."""

        def items(self):
            return [(key, b"old") for key in self]

    output = Output()
    output.run(path, Moving(a=b"new"))
    assert output.items == {"a": "new"}
    assert output.run(path, {"a": b"old"}).changed == ["a"]


def test_empty_input_and_a_manifest_used_twice(path):
    output = Output()
    assert output.run(path, {}).full and path.exists()
    assert not output.run(path, {}).full
    manifest = Manifest(path, "1")
    for expected in (["a"], []):
        report = manifest.run({"a": b"1"}, output.process, output.discard, output.clear)
        assert report.added == expected
