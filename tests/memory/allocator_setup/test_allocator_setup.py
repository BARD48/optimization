import os
import subprocess
import sys

import pytest

from velopt.memory.allocator_setup import (
    UnsupportedAllocator,
    allocator_environment,
    optimized,
    supported,
)
from velopt.memory.allocator_setup.baseline import plain_environment
from velopt.memory.allocator_setup.benchmark import Load, in_child

MAP, TRIM = "MALLOC_MMAP_THRESHOLD_", "MALLOC_TRIM_THRESHOLD_"
real_glibc = pytest.mark.skipif(not supported({}), reason="needs glibc on Linux")


def pretend(monkeypatch, platform, library):
    monkeypatch.setattr(optimized.sys, "platform", platform)

    def confstr(name):
        assert name == "CS_GNU_LIBC_VERSION"
        if isinstance(library, Exception):
            raise library
        return library

    monkeypatch.setattr(optimized.os, "confstr", confstr, raising=False)


@pytest.fixture
def glibc(monkeypatch):
    pretend(monkeypatch, "linux", "glibc 2.36")


@pytest.mark.usefixtures("glibc")
def test_both_thresholds_are_added_to_a_copy():
    given = {"PATH": "/bin"}
    result = allocator_environment(environment=given)
    assert result == {"PATH": "/bin", MAP: "131072", TRIM: "131072"}
    assert given == {"PATH": "/bin"}
    assert allocator_environment(8192, trim=0, environment={}) == {MAP: "8192", TRIM: "0"}


@pytest.mark.usefixtures("glibc")
def test_the_default_is_the_environment_of_this_process(monkeypatch):
    monkeypatch.setenv("VELOPT_TEST_MARK", "here")
    for name in (MAP, TRIM, "GLIBC_TUNABLES", "LD_PRELOAD"):
        monkeypatch.delenv(name, raising=False)
    before = dict(os.environ)
    result = allocator_environment()
    assert result == {**before, MAP: "131072", TRIM: "131072"}
    assert dict(os.environ) == before == plain_environment()


@pytest.mark.usefixtures("glibc")
@pytest.mark.parametrize(
    ("own", "added"),
    [
        ({MAP: "1000000"}, {TRIM: "8192"}),
        ({TRIM: "5"}, {MAP: "8192"}),
        ({MAP: ""}, {TRIM: "8192"}),
        ({"GLIBC_TUNABLES": "glibc.malloc.mmap_threshold=70000"}, {TRIM: "8192"}),
        (
            {"GLIBC_TUNABLES": "glibc.malloc.check=1:glibc.malloc.trim_threshold=0"},
            {MAP: "8192"},
        ),
        ({"GLIBC_TUNABLES": "glibc.malloc.mmap_threshold_x=1"}, {MAP: "8192", TRIM: "8192"}),
    ],
)
def test_a_setting_that_is_there_already_wins(own, added):
    assert allocator_environment(8192, environment=own) == {**own, **added}


@pytest.mark.parametrize(
    ("platform", "library", "reason"),
    [
        ("win32", "glibc 2.36", "win32"),
        ("darwin", "glibc 2.36", "darwin"),
        ("linux", None, "another C library"),
        ("linux", "", "another C library"),
        ("linux", ValueError("unrecognized configuration name"), "another C library"),
        ("linux", OSError(22, "invalid"), "another C library"),
    ],
)
def test_where_it_would_do_nothing_it_says_so(monkeypatch, platform, library, reason):
    pretend(monkeypatch, platform, library)
    assert supported({}) is False
    with pytest.raises(UnsupportedAllocator, match=reason):
        allocator_environment(environment={})


@pytest.mark.usefixtures("glibc")
def test_another_allocator_is_noticed():
    assert supported({}) and supported({"LD_PRELOAD": "/lib/libfaketime.so"})
    for library in ("/usr/lib/libjemalloc.so.2", "libtcmalloc.so", "/a.so:/b/libmimalloc.so"):
        assert not supported({"LD_PRELOAD": library})
        with pytest.raises(UnsupportedAllocator, match="LD_PRELOAD"):
            allocator_environment(environment={"LD_PRELOAD": library})


@pytest.mark.usefixtures("glibc")
@pytest.mark.parametrize("threshold", [0, 4095, optimized.LARGEST + 1, -1])
def test_a_threshold_that_glibc_would_ignore_is_refused(threshold):
    with pytest.raises(ValueError, match="threshold"):
        allocator_environment(threshold, environment={})
    with pytest.raises(ValueError, match="trim"):
        allocator_environment(trim=-1, environment={})


def test_the_child_of_the_benchmark_works_everywhere():
    outcome = in_child(Load(3, 10_000), plain_environment())
    assert outcome.kept == 6000
    assert (outcome.retained is None) == (not sys.platform.startswith("linux"))


@real_glibc
def test_the_child_sees_the_settings_and_gives_the_same_result():
    code = f"import os; print(os.environ[{MAP!r}])"
    environment = allocator_environment(65536, environment=clean())
    done = subprocess.run(
        [sys.executable, "-I", "-S", "-c", code],
        env=environment,
        capture_output=True,
        text=True,
        timeout=30,
        check=True,
    )
    assert done.stdout.strip() == "65536"


@real_glibc
def test_a_child_with_fixed_thresholds_returns_what_it_freed():
    load = Load(40, 512 * 1024)
    usual = in_child(load, clean())
    fixed = in_child(load, allocator_environment(environment=clean()))
    assert (usual.checksum, usual.kept) == (fixed.checksum, fixed.kept)
    total = load.count * load.size
    assert usual.retained > total / 2  # the buffers were freed, and the process still has them
    assert fixed.retained < total / 4


def clean():
    """This process's environment without settings of its own."""
    ours = {MAP, TRIM, "GLIBC_TUNABLES", "LD_PRELOAD"}
    return {name: value for name, value in os.environ.items() if name not in ours}
