import errno
import os
import shutil
import sys
from types import SimpleNamespace

import pytest

from velopt.reliability.room_check import NotEnoughSpace, Room, require_space
from velopt.reliability.room_check.benchmark import SUITE


class Usage:
    def __init__(self, free):
        self.free = free
        self.asked = []

    def __call__(self, path):
        self.asked.append(path)
        return SimpleNamespace(free=self.free)


@pytest.mark.parametrize(
    ("last_size", "factor", "floor", "needed"),
    [(100, 1.5, 20, 170), (101, 1.5, 20, 172), (None, 1.5, 20, 20), (0, 2, 0, 0), (10, 1, 0, 10)],
)
def test_exactly_enough_is_enough_and_one_byte_less_is_not(
    tmp_path, last_size, factor, floor, needed
):
    options = {"last_size": last_size, "factor": factor, "floor": floor}
    assert require_space(tmp_path, usage=Usage(needed), **options) == Room(needed, needed)
    with pytest.raises(NotEnoughSpace) as caught:
        require_space(tmp_path, usage=Usage(needed - 1), **options)
    assert (caught.value.needed, caught.value.free) == (needed, needed - 1)


def test_the_error_is_that_of_a_full_disk_and_says_what_is_missing(tmp_path):
    target = tmp_path / "backup.tar"
    with pytest.raises(OSError) as caught:
        require_space(target, last_size=40 * 1024**3, factor=1, floor=512, usage=Usage(3 * 1024**2))
    assert caught.value.errno == errno.ENOSPC and caught.value.filename == str(target)
    assert "40.0 GiB needed, 3.0 MiB free" in str(caught.value)


def test_a_path_that_does_not_exist_yet_is_judged_by_the_nearest_folder(tmp_path):
    usage = Usage(10**12)
    require_space(tmp_path / "a" / "b" / "c.db", usage=usage)
    (tmp_path / "a").mkdir()
    require_space(str(tmp_path / "a" / "b" / "c.db"), usage=usage)
    assert usage.asked == [os.path.realpath(tmp_path), os.path.realpath(tmp_path / "a")]


def test_a_link_leads_to_the_disk_behind_it(tmp_path):
    real, link, usage = tmp_path / "other disk", tmp_path / "link", Usage(10**12)
    real.mkdir()
    try:
        link.symlink_to(real, target_is_directory=True)
    except OSError:
        pytest.skip("this account may not make links")
    require_space(link / "new" / "file", usage=usage)
    assert usage.asked == [os.path.realpath(real)]


def test_a_relative_path_is_seen_from_the_current_folder(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    usage = Usage(10**12)
    require_space("result.bin", usage=usage)
    assert usage.asked == [os.path.realpath(tmp_path)]


@pytest.mark.skipif(sys.platform != "win32", reason="only Windows has drives")
def test_a_drive_that_is_not_there():
    missing = [f"{letter}:\\" for letter in "QRSTUVWXYZ" if not os.path.exists(f"{letter}:\\")]
    with pytest.raises(FileNotFoundError):
        require_space(missing[0] + "backup.tar")


def test_the_real_disk(tmp_path):
    room = require_space(tmp_path / "small", last_size=1000, floor=0)
    assert room.needed == 1200 and 0 < room.free <= shutil.disk_usage(tmp_path).total
    with pytest.raises(NotEnoughSpace, match="TiB needed"):
        require_space(tmp_path / "huge", last_size=2**60)


@pytest.mark.parametrize("wrong", [{"last_size": -1}, {"factor": 0}, {"floor": -1}])
def test_wrong_arguments(tmp_path, wrong):
    with pytest.raises(ValueError):
        require_space(tmp_path, **wrong)


def test_the_benchmark_wastes_nothing():
    plan = SUITE.datasets["small"]()
    hope, ask = (variant.run(plan) for variant in SUITE.variants)
    assert SUITE.equivalent(hope, ask) and set(ask.results) == {"done", "no space"}
    assert hope.wasted > 0 == ask.wasted
