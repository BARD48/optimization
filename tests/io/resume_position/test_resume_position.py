import os
import random

import pytest

from velopt.io.resume_position import LineTooLong, PositionedReader
from velopt.io.resume_position.baseline import ForgetfulReader


@pytest.fixture
def log(tmp_path):
    return tmp_path / "app.log"


def reader(log, **options):
    return PositionedReader(log, log.with_name("position"), **options)


def append(path, data):
    with open(path, "ab") as file:
        file.write(data)


def drain(source):
    lines = []
    while batch := source.read():
        lines += batch
        source.commit()
    return lines


def test_a_restart_continues_after_the_last_commit(log):
    append(log, b"a\nb\n")
    first = reader(log)
    assert first.read() == [b"a", b"b"]
    first.commit()
    assert first.read() == []
    append(log, b"c\n\nd\r\n")
    assert first.read() == [b"c", b"", b"d\r"]
    assert reader(log).read() == [b"c", b"", b"d\r"]  # that was not committed
    first.commit()
    assert reader(log).read() == []
    assert not first.gap


def test_without_a_commit_the_same_lines_come_again(log):
    append(log, b"a\n")
    source = reader(log)
    assert source.read() == source.read() == [b"a"]
    append(log, b"b\n")
    assert source.read() == [b"a", b"b"]
    source.commit()
    source.commit()
    assert source.read() == []


def test_an_unfinished_line_waits(log):
    append(log, b"a\nhal")
    source = reader(log)
    assert drain(source) == [b"a"]
    append(log, b"f")
    assert source.read() == []
    append(log, b"\nb")
    assert drain(reader(log)) == [b"half"]


def test_a_missing_and_an_empty_file(log):
    source = reader(log)
    assert source.read() == []
    source.commit()
    assert not list(log.parent.iterdir())
    append(log, b"")
    assert source.read() == [] and not source.gap


def test_the_rest_of_a_renamed_file_comes_first(log):
    append(log, b"a\nb\n")
    source = reader(log)
    drain(source)
    append(log, b"c\nd")
    log.rename(log.with_name("app.log.1"))
    assert drain(source) == [b"c"]  # the writer may still finish the last line
    append(log.with_name("app.log.1"), b"d\nlast")
    append(log, b"new\n")
    assert source.read() == [b"dd", b"last"]
    source.commit()
    assert source.read() == [b"new"] and not source.gap
    source.commit()
    append(log, b"newer\n")
    assert drain(reader(log)) == [b"newer"]


def test_a_lost_file_is_reported_as_a_gap(log):
    append(log, b"a\nb\n")
    drain(reader(log))
    log.replace(log.with_name("elsewhere"))
    append(log, b"c\n")
    source = reader(log)
    assert source.read() == [b"c"] and source.gap
    source.commit()
    append(log, b"d\n")
    assert source.read() == [b"d"] and not source.gap


@pytest.mark.parametrize("new", [b"x\n", b"other content of the same length\n" * 3, b"z\n" * 500])
def test_a_file_cut_short_in_place_starts_again(log, new):
    append(log, b"first content of the same length\n" * 3)
    source = reader(log)
    drain(source)
    with open(log, "wb"):
        pass
    assert source.read() == [] and source.gap
    append(log, new)
    assert source.read() == new.split(b"\n")[:-1] and source.gap


def test_batches_are_limited(log):
    lines = [b"x" * n for n in range(30)]
    append(log, b"".join(line + b"\n" for line in lines))
    source = reader(log, max_bytes=30)
    batches = []
    while batch := source.read():
        assert sum(len(line) + 1 for line in batch) <= 30
        batches += batch
        source.commit()
    assert batches == lines
    append(log, b"y" * 30 + b"\n")
    with pytest.raises(LineTooLong):
        source.read()
    assert reader(log, max_bytes=31).read() == [b"y" * 30]


def test_a_crash_while_saving_keeps_the_old_position(log, monkeypatch):
    append(log, b"a\n")
    source = reader(log)
    drain(source)
    append(log, b"b\n")
    assert source.read() == [b"b"]

    def crash(*args):
        raise OSError("no power")

    with monkeypatch.context() as patch:
        patch.setattr(os, "replace", crash)
        with pytest.raises(OSError):
            source.commit()
    assert reader(log).read() == [b"b"]


@pytest.mark.parametrize("content", ["", "{", "[]", '{"position": 1}'])
def test_an_unreadable_state_is_an_error(log, content):
    log.with_name("position").write_text(content)
    with pytest.raises(ValueError, match="holds no position"):
        reader(log)
    with pytest.raises(ValueError):
        PositionedReader(log, log, max_bytes=0)


def test_names_with_pattern_characters(tmp_path):
    log = tmp_path / "app[1].log"
    append(log, b"a\n")
    source = reader(log)
    drain(source)
    append(log, b"b\n")
    log.rename(tmp_path / "app[1].log.1")
    append(log, b"c\n")
    assert drain(source) == [b"b", b"c"]


def test_nothing_is_lost_in_a_random_history(log):
    pick = random.Random(8)
    written, received, source, rotations = [], [], reader(log, max_bytes=200), 0
    for step in range(150):
        action = pick.random()
        if action < 0.6:
            written.append(b"line %d" % step)
            append(log, written[-1] + b"\n")
        elif action < 0.65:
            append(log, b"early %d\n" % step)
            received += drain(source)  # no file may come and go between two reads
            append(log, b"late %d\n" % step)
            written += [b"early %d" % step, b"late %d" % step]
            rotations += 1
            log.rename(log.with_name(f"app.log.{rotations}"))
            received += drain(source)
        elif action < 0.8:
            source = reader(log, max_bytes=200)
        else:
            batch = source.read()
            if pick.random() < 0.7:  # otherwise the process dies before the commit
                received += batch
                source.commit()
        assert not source.gap
    assert received + drain(source) == written and rotations > 2


def test_a_forgetful_reader_delivers_everything_again(log):
    append(log, b"a\nb\n")
    assert ForgetfulReader(log).read() == [b"a", b"b"]
    append(log, b"c\n")
    again = ForgetfulReader(log)
    assert again.read() == [b"a", b"b", b"c"] and again.read() == []
