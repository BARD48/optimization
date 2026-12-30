import os
import sys

import pytest

from experiments.memory.fewer_arenas import (
    UnsupportedAllocator,
    arena_environment,
    optimized,
    supported,
)
from experiments.memory.fewer_arenas.baseline import plain_environment
from experiments.memory.fewer_arenas.benchmark import Load, in_child

real_glibc = pytest.mark.skipif(not supported({}), reason="needs glibc on Linux")


def pretend(monkeypatch, platform, library):
    def confstr(name):
        assert name == "CS_GNU_LIBC_VERSION"
        if isinstance(library, Exception):
            raise library
        return library

    monkeypatch.setattr(optimized.sys, "platform", platform)
    monkeypatch.setattr(optimized.os, "confstr", confstr, raising=False)


@pytest.fixture
def glibc(monkeypatch):
    pretend(monkeypatch, "linux", "glibc 2.36")


@pytest.mark.usefixtures("glibc")
def test_the_limit_is_added_to_a_copy():
    given = {"PATH": "/bin"}
    assert arena_environment(environment=given) == {"PATH": "/bin", "MALLOC_ARENA_MAX": "2"}
    assert arena_environment(1, environment=given)["MALLOC_ARENA_MAX"] == "1"
    assert given == {"PATH": "/bin"}


@pytest.mark.usefixtures("glibc")
def test_the_default_is_the_environment_of_this_process(monkeypatch):
    for name in ("MALLOC_ARENA_MAX", "GLIBC_TUNABLES", "LD_PRELOAD"):
        monkeypatch.delenv(name, raising=False)
    before = dict(os.environ)
    assert arena_environment(3) == {**before, "MALLOC_ARENA_MAX": "3"}
    assert dict(os.environ) == before == plain_environment()


@pytest.mark.usefixtures("glibc")
@pytest.mark.parametrize(
    "own",
    [
        {"MALLOC_ARENA_MAX": "7"},
        {"MALLOC_ARENA_MAX": ""},
        {"GLIBC_TUNABLES": "glibc.malloc.check=1:glibc.malloc.arena_max=7"},
    ],
)
def test_a_limit_that_is_there_already_wins(own):
    assert arena_environment(2, environment=own) == own


@pytest.mark.parametrize(
    ("platform", "library", "reason"),
    [
        ("win32", "glibc 2.36", "win32"),
        ("darwin", "glibc 2.36", "darwin"),
        ("linux", None, "another C library"),
        ("linux", ValueError("unrecognized configuration name"), "another C library"),
    ],
)
def test_where_it_would_do_nothing_it_says_so(monkeypatch, platform, library, reason):
    pretend(monkeypatch, platform, library)
    assert supported({}) is False
    with pytest.raises(UnsupportedAllocator, match=reason):
        arena_environment(environment={})


@pytest.mark.usefixtures("glibc")
def test_another_allocator_and_wrong_numbers_are_refused():
    assert supported({}) and not supported({"LD_PRELOAD": "libjemalloc.so"})
    with pytest.raises(UnsupportedAllocator, match="LD_PRELOAD"):
        arena_environment(environment={"LD_PRELOAD": "libjemalloc.so"})
    for arenas in (0, -1):
        with pytest.raises(ValueError, match="arenas"):
            arena_environment(arenas, environment={})


def test_the_child_of_the_benchmark_works_everywhere():
    outcome = in_child(Load(3, 100), plain_environment())
    assert outcome.kept == 3 * 2 * 5000
    assert (outcome.retained is None) == (not sys.platform.startswith("linux"))


@real_glibc
def test_threads_that_take_turns_hold_less_with_fewer_arenas():
    ours = {"MALLOC_ARENA_MAX", "GLIBC_TUNABLES", "LD_PRELOAD"}
    clean = {name: value for name, value in os.environ.items() if name not in ours}
    load = Load(6, 1000)
    many = in_child(load, {**clean, "MALLOC_ARENA_MAX": "8"})
    one = in_child(load, arena_environment(1, environment=clean))
    assert (many.checksum, many.kept) == (one.checksum, one.kept)
    made_by_one_thread = load.blocks * 5000
    assert many.retained > 4 * made_by_one_thread  # each thread keeps what it has freed
    assert one.retained < 2 * made_by_one_thread  # they use the same space one after another
