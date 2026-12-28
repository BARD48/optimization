import os
import random
import shutil

import pytest

from velopt.measurement.direct_counters import CounterFiles, CounterSample, counter_rates
from velopt.measurement.direct_counters import optimized as module
from velopt.measurement.direct_counters.baseline import by_process, by_query
from velopt.measurement.direct_counters.benchmark import CounterFolder, same_counters


@pytest.fixture
def root(tmp_path):
    return tmp_path


def put(root, name, **files):
    folder = root / name
    folder.mkdir(exist_ok=True)
    for file, text in files.items():
        (folder / file).write_bytes(text.encode())
    return folder


def ticking():
    now = [100.0]

    def clock():
        now[0] += 1
        return now[0]

    return clock


def test_numbers_and_lines_with_keys(root):
    put(root, "a", usage="120\n", stat="user 5\nsystem  7\n", other="9\n")
    put(root, "b", usage="0\n", stat="user 1\n")
    (root / "a file").write_text("1\n")
    sample = CounterFiles(root, ["usage", "stat"], clock=ticking()).sample()
    assert sample.objects == {
        "a": {"usage": 120, "stat:user": 5, "stat:system": 7},
        "b": {"usage": 0, "stat:user": 1},
    }
    assert sample.unknown == frozenset()
    assert (sample.at, sample.seconds, sample.files) == (101, 1, 4)


@pytest.mark.parametrize("seed", range(3))
def test_the_same_counters_as_the_interface(root, seed):
    pick = random.Random(seed)
    texts = ("7\n", "7", "", "\n", "a 1\nb 2\n", "a 1\nb 2", "a 1\nb\n", "x\n", "-3 4 5\n")
    for number in range(20):
        chosen = {file: pick.choice(texts) for file in "pqr" if pick.random() < 0.8}
        put(root, f"object {number}", **chosen)
    expected = by_query(root, ["p", "q"])
    result = CounterFiles(root, ["p", "q"]).sample()
    assert same_counters(expected, result)
    assert result.unknown and any(result.objects.values())
    assert result.files == 2 * len(result.objects) == 40


@pytest.mark.parametrize(
    "content",
    [
        b"",
        b"\n",
        b"12",
        b"a 1\nb 2",
        b"a 1\nb\n",
        b"1.5\n",
        b"-1\n",
        b"1 2 3\n",
        b"1\n2\n",
        b"\xff\0\n",
    ],
)
def test_what_is_not_a_complete_number_is_unknown_and_not_zero(root, content):
    put(root, "a", good="1\n")
    (root / "a" / "bad").write_bytes(content)
    sample = CounterFiles(root, ["good", "bad"]).sample()
    assert sample.objects == {"a": {"good": 1}}
    assert sample.unknown == {("a", "bad")}


def test_missing_unreadable_and_huge_files_are_unknown(root):
    folder = put(root, "a", huge="k 1\n" * 20_000)
    (folder / "folder").mkdir()  # cannot be read as a file on any system
    sample = CounterFiles(root, ["missing", "folder", "huge"]).sample()
    assert sample.objects == {"a": {}}
    assert sample.unknown == {("a", "missing"), ("a", "folder"), ("a", "huge")}


def test_objects_appear_and_disappear_between_samples(root):
    reader = CounterFiles(root, ["n"], clock=ticking())
    put(root, "a", n="10\n")
    put(root, "b", n="10\n")
    first = reader.sample()
    shutil.rmtree(root / "a")
    put(root, "b", n="14\n")
    put(root, "c", n="99\n")
    second = reader.sample()
    assert set(second.objects) == {"b", "c"}
    assert counter_rates(first, second) == {"b": {"n": 2.0}, "c": {"n": None}}


def test_an_object_that_vanishes_while_it_is_read_is_left_out(root, monkeypatch):
    put(root, "a", m="1\n", n="2\n")
    put(root, "b", m="3\n", n="4\n")
    real = module._read

    def read(path, file):
        found = real(path, file)
        if path.endswith(os.path.join("a", "m")):
            shutil.rmtree(root / "a")
        return found

    monkeypatch.setattr(module, "_read", read)
    sample = CounterFiles(root, ["m", "n"]).sample()
    assert sample.objects == {"b": {"m": 3, "n": 4}} and not sample.unknown


def test_a_reset_or_unknown_counter_has_no_rate():
    def sample(at, **counters):
        return CounterSample(at, {"a": counters}, frozenset(), 0, 0.0)

    before = sample(10.0, grows=5, same=5, reset=5, lost=5)
    after = sample(12.0, grows=9, same=5, reset=4, new=1)
    assert counter_rates(before, after) == {
        "a": {"grows": 2.0, "same": 0.0, "reset": None, "lost": None, "new": None}
    }
    for second in (before, sample(9.0)):
        with pytest.raises(ValueError, match="later"):
            counter_rates(before, second)


def test_a_link_to_a_folder_is_not_an_object(root):
    put(root, "a", n="1\n")
    try:
        os.symlink(root / "a", root / "link", target_is_directory=True)
    except OSError:
        pytest.skip("links need a privilege here")
    assert set(CounterFiles(root, ["n"]).sample().objects) == {"a"}


def test_an_empty_root_is_fine_and_a_missing_one_an_error(root):
    sample = CounterFiles(root, ["n"]).sample()
    assert (sample.objects, sample.unknown, sample.files) == ({}, frozenset(), 0)
    with pytest.raises(FileNotFoundError):
        CounterFiles(root / "nowhere", ["n"]).sample()


@pytest.mark.parametrize("files", [[], [""], "cpu.stat"])
def test_a_wrong_list_of_files_is_refused(root, files):
    with pytest.raises(ValueError, match="files"):
        CounterFiles(root, files)


def test_every_file_is_opened_once_and_closed(root, monkeypatch):
    for number in range(10):
        put(root, f"o{number}", n="1\n", m="bad", x="5\n")
    real_open, real_close, opened, closed = os.open, os.close, [], []

    def counted_open(path, flags, *rest, **options):
        handle = real_open(path, flags, *rest, **options)
        opened.append(handle)
        return handle

    def counted_close(handle):
        closed.append(handle)
        real_close(handle)

    with monkeypatch.context() as patch:
        patch.setattr(module.os, "open", counted_open)
        patch.setattr(module.os, "close", counted_close)
        sample = CounterFiles(root, ["n", "m", "n"]).sample()
    assert len(opened) == len(closed) == sample.files == 20


def test_a_process_for_each_object_gives_the_same():
    folder = CounterFolder(1)
    wanted = ("cpu.stat", "pids.current")
    assert same_counters(
        by_process(folder.root, wanted), CounterFiles(folder.root, wanted).sample()
    )
    folder.remove()
    assert not folder.root.exists()
