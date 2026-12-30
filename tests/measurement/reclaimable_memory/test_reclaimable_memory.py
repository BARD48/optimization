from pathlib import Path

import pytest

from velopt.measurement.reclaimable_memory import read_group_memory, split_group_memory
from velopt.measurement.reclaimable_memory.baseline import memory_in_use, nearly_full
from velopt.measurement.reclaimable_memory.benchmark import SUITE

NEW = """anon 1000
file 700
kernel 90
kernel_stack 10
pagetables 20
sec_pagetables 1
percpu 2
sock 5
vmalloc 3
shmem 200
zswap 0
file_mapped 50
file_dirty 30
file_writeback 7
inactive_anon 1100
active_anon 100
inactive_file 300
active_file 200
unevictable 0
slab_reclaimable 40
slab_unreclaimable 15
slab 55
workingset_refault_file 123456
something_new 77
"""


def without(*names, text=NEW):
    return "".join(line for line in text.splitlines(keepends=True) if line.split()[0] not in names)


def test_the_parts_of_a_group():
    memory = split_group_memory(NEW, "1800\n")
    assert (memory.total, memory.anonymous, memory.shared) == (1800, 1000, 200)
    assert (memory.kernel, memory.sockets, memory.kernel_caches) == (90, 5, 40)
    assert (memory.files, memory.unwritten) == (500, 37)
    assert memory.droppable == 500 - 37 + 40
    assert memory.needed == 1800 - 503


def test_shared_memory_is_counted_once():
    memory = split_group_memory(NEW, "1795")
    parts = (memory.anonymous, memory.shared, memory.kernel, memory.sockets, memory.files)
    assert sum(parts) == 1795 and memory.unexplained == 0


def test_a_group_with_only_shared_memory_has_nothing_to_drop():
    text = "anon 0\nfile 500\nshmem 500\nkernel 0\nsock 0\nfile_dirty 0\nfile_writeback 0\n"
    memory = split_group_memory(text, "500")
    assert memory.files == memory.droppable == 0 and memory.needed == 500


def test_older_kernels_have_no_sum_of_their_parts():
    memory = split_group_memory(without("kernel"), "1800")
    assert memory.kernel == 10 + 20 + 2 + 3 + 55
    assert split_group_memory(without("kernel", "slab"), "1800").kernel is None


@pytest.mark.parametrize(
    ("missing", "unknown"),
    [
        ("anon", {"anonymous", "unexplained"}),
        ("shmem", {"shared", "files", "droppable", "needed", "unexplained"}),
        ("file", {"files", "droppable", "needed", "unexplained"}),
        ("file_dirty", {"unwritten", "droppable", "needed"}),
        ("sock", {"sockets", "unexplained"}),
        ("slab_reclaimable", {"kernel_caches"}),
    ],
)
def test_a_missing_figure_is_none_and_so_is_what_depends_on_it(missing, unknown):
    memory = split_group_memory(without(missing), "1800")
    names = (
        *("total", "anonymous", "shared", "kernel", "sockets", "files", "unwritten"),
        *("kernel_caches", "droppable", "needed", "unexplained"),
    )
    assert {name for name in names if getattr(memory, name) is None} == unknown


@pytest.mark.parametrize("current", [None, "", "max\n", "-5"])
def test_without_a_total_nothing_is_called_needed(current):
    memory = split_group_memory(NEW, current)
    assert memory.total is None and memory.needed is None and memory.droppable == 503


def test_unknown_lines_are_kept_and_broken_ones_skipped():
    memory = split_group_memory(NEW + "\nbroken\nnegative -4\nhalf 1.5\nlate 9\n", "1800")
    assert memory.raw["something_new"] == 77 and memory.raw["late"] == 9
    assert memory.raw["workingset_refault_file"] == 123456
    assert not {"broken", "negative", "half", ""} & set(memory.raw)


def test_nothing_at_all():
    memory = split_group_memory("")
    assert memory.raw == {} and memory.droppable is None and memory.unexplained is None


def test_counters_that_lag_do_not_make_negative_figures():
    text = "file 100\nshmem 120\nfile_dirty 30\nfile_writeback 0\n"
    memory = split_group_memory(text, "10")
    assert memory.files == 0 and memory.droppable == 0 and memory.needed == 10


def test_a_folder_is_read(tmp_path):
    (tmp_path / "memory.stat").write_text(NEW)
    assert read_group_memory(tmp_path).total is None  # the root group
    (tmp_path / "memory.current").write_text("1800\n")
    assert read_group_memory(tmp_path) == split_group_memory(NEW, "1800")
    with pytest.raises(FileNotFoundError):
        read_group_memory(tmp_path / "missing")


@pytest.mark.skipif(
    not Path("/sys/fs/cgroup/memory.stat").exists(), reason="needs Linux with cgroup v2"
)
def test_the_real_files():
    memory = read_group_memory()
    assert memory.anonymous > 0 and memory.files >= 0 and memory.kernel > 0
    assert memory.shared is not None and memory.droppable is not None
    if memory.total is not None:
        assert 0 <= memory.needed <= memory.total
        assert abs(memory.unexplained) < 0.2 * memory.total + (64 << 20)


def test_the_usual_figure_cannot_tell_them_apart():
    assert memory_in_use("950\n") == 950 and nearly_full("950", 1000)
    groups = SUITE.datasets["small"]()
    one, split = (variant.run(groups) for variant in SUITE.variants)
    assert SUITE.equivalent(one, split)
    assert one.false == 400 and (split.false, split.missed) == (0, 0)
