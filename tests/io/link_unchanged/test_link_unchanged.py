import errno
import os
import random
import stat
import subprocess
import sys

import pytest

from velopt.io.link_unchanged import CloneError, clone_tree, replace_file
from velopt.io.link_unchanged import optimized as module
from velopt.io.link_unchanged.baseline import copy_tree
from velopt.io.link_unchanged.benchmark import SUITE


@pytest.fixture
def source(tmp_path):
    folder = tmp_path / "source"
    (folder / "data" / "deep").mkdir(parents=True)
    (folder / "empty").mkdir()
    (folder / "settings").mkdir()
    (folder / "data" / "big.bin").write_bytes(b"b" * 5000)
    (folder / "data" / "deep" / "more.bin").write_bytes(b"m" * 300)
    (folder / "settings" / "run.json").write_bytes(b"{}")
    (folder / "read me.txt").write_bytes(b"hello")
    return folder


def contents(folder):
    return {
        path.relative_to(folder).as_posix(): None if path.is_dir() else path.read_bytes()
        for path in folder.rglob("*")
    }


def shared(folder, other):
    """Names whose files are one and the same in both folders."""
    return {
        name
        for name, data in contents(folder).items()
        if data is not None and os.path.samefile(folder / name, other / name)
    }


def test_what_stays_is_shared_and_what_is_edited_is_not(source, tmp_path):
    target = tmp_path / "clone"
    report = clone_tree(source, target, edited=["settings", "read me.txt"])
    assert contents(target) == contents(source)
    assert shared(source, target) == {"data/big.bin", "data/deep/more.bin"}
    assert (report.linked, report.linked_bytes) == (2, 5300)
    assert (report.copied, report.copied_bytes, report.refused_links) == (2, 7, 0)


@pytest.mark.parametrize("seed", range(3))
def test_random_folders_equal_a_full_copy(tmp_path, seed):
    pick = random.Random(seed)
    source, folders = tmp_path / "source", [""]
    source.mkdir()
    for number in range(5):
        folders.append(f"{pick.choice(folders)}/d{number}".strip("/"))
        (source / folders[-1]).mkdir()
    files = {}
    for number in range(12):
        name = f"{pick.choice(folders)}/f{number}".strip("/")
        files[name] = pick.randbytes(pick.choice((0, 10, 3000)))
        (source / name).write_bytes(files[name])
    edited = pick.sample([*folders[1:], *files], 4)
    report = clone_tree(source, tmp_path / "clone", edited=edited)
    copy_tree(source, tmp_path / "copy")
    assert contents(tmp_path / "clone") == contents(tmp_path / "copy") == contents(source)
    copied = {n for n in files if any(n == e or n.startswith(f"{e}/") for e in edited)}
    assert shared(source, tmp_path / "clone") == files.keys() - copied
    assert report.linked + report.copied == len(files)
    assert report.copied_bytes == sum(len(files[name]) for name in copied)


def test_edits_in_the_clone_do_not_reach_the_source(source, tmp_path):
    before, target = contents(source), tmp_path / "clone"
    clone_tree(source, target, edited=["settings/run.json"])
    (target / "settings" / "run.json").write_bytes(b"changed in place")
    replace_file(target / "data" / "big.bin", b"replaced")
    (target / "read me.txt").unlink()
    assert contents(source) == before
    assert (target / "data" / "big.bin").read_bytes() == b"replaced"
    replace_file(source / "data" / "deep" / "more.bin", b"new in the source")
    assert (target / "data" / "deep" / "more.bin").read_bytes() == b"m" * 300


@pytest.mark.parametrize("code", [errno.EXDEV, errno.EPERM, errno.EMLINK, errno.EINVAL])
def test_a_refused_link_becomes_a_copy(source, tmp_path, monkeypatch, code):
    real = os.link

    def link(old, new):
        if os.fspath(old).endswith("big.bin"):
            raise OSError(code, "refused")
        real(old, new)

    monkeypatch.setattr(module.os, "link", link)
    report = clone_tree(source, tmp_path / "clone")
    assert contents(tmp_path / "clone") == contents(source)
    assert (report.linked, report.copied, report.refused_links) == (3, 1, 1)
    assert "data/big.bin" not in shared(source, tmp_path / "clone")


def test_everything_can_be_edited(source, tmp_path):
    report = clone_tree(source, tmp_path / "clone", edited=["."])
    assert report.linked == 0 and report.copied == 4
    assert shared(source, tmp_path / "clone") == set()


@pytest.mark.parametrize("name", ["settings/ran.json", "sett", "../source", "data/big.bin/x"])
def test_a_misspelled_name_is_refused_before_anything_is_made(source, tmp_path, name):
    with pytest.raises(CloneError, match="not in the source"):
        clone_tree(source, tmp_path / "clone", edited=["settings", name])
    assert not (tmp_path / "clone").exists()


def test_a_target_inside_of_the_source_or_one_that_exists_is_refused(source, tmp_path):
    for inside in (source / "data" / "clone", source):
        with pytest.raises(CloneError, match="inside"):
            clone_tree(source, inside)
    (tmp_path / "there").mkdir()
    (tmp_path / "there" / "mine").write_bytes(b"x")
    with pytest.raises(FileExistsError):
        clone_tree(source, tmp_path / "there")
    assert (tmp_path / "there" / "mine").read_bytes() == b"x"
    clone_tree(source, tmp_path / "source2")  # only the beginning of the name is the same


def test_a_failure_in_the_middle_leaves_no_target(source, tmp_path, monkeypatch):
    before, made = contents(source), []

    def copy(old, new):
        made.append(new)
        raise OSError(errno.ENOSPC, "disk full")

    monkeypatch.setattr(module.shutil, "copy2", copy)
    with pytest.raises(OSError, match="disk full"):
        clone_tree(source, tmp_path / "clone", edited=["settings"])
    assert made and not (tmp_path / "clone").exists()
    assert contents(source) == before


def link_or_skip(to, link, **options):
    try:
        os.symlink(to, link, **options)
    except OSError:
        pytest.skip("symbolic links need a privilege here")


def test_symbolic_links_are_made_again_and_not_followed(source, tmp_path):
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "secret").write_bytes(b"s")
    link_or_skip("read me.txt", source / "to file")
    link_or_skip(outside, source / "to folder", target_is_directory=True)
    link_or_skip("nowhere", source / "dangling")
    clone_tree(source, tmp_path / "clone")
    for name in ("to file", "to folder", "dangling"):
        assert os.readlink(tmp_path / "clone" / name) == os.readlink(source / name)
    assert (tmp_path / "clone" / "to file").read_bytes() == b"hello"


@pytest.mark.skipif(sys.platform != "win32", reason="junctions exist on Windows only")
def test_a_junction_is_refused(source, tmp_path):
    command = ["cmd", "/c", "mklink", "/J", str(source / "loop"), str(source)]
    subprocess.run(command, check=True, capture_output=True, timeout=30)
    with pytest.raises(CloneError, match="junction"):
        clone_tree(source, tmp_path / "clone")
    os.rmdir(source / "loop")


@pytest.mark.skipif(not hasattr(os, "mkfifo"), reason="needs named pipes")
def test_a_pipe_is_refused(source, tmp_path):
    os.mkfifo(source / "pipe")
    with pytest.raises(CloneError, match="neither"):
        clone_tree(source, tmp_path / "clone")


def test_replacing_keeps_the_permissions_and_leaves_nothing_over(source):
    path = source / "read me.txt"
    os.chmod(path, 0o640)
    before = stat.S_IMODE(path.stat().st_mode)
    replace_file(path, b"new")
    assert path.read_bytes() == b"new" and stat.S_IMODE(path.stat().st_mode) == before
    assert len(os.listdir(source)) == 4


def test_a_failed_replacement_changes_nothing(source, monkeypatch):
    path = source / "read me.txt"
    with pytest.raises(FileNotFoundError):
        replace_file(source / "unknown", b"x")

    def refuse(old, new):
        raise PermissionError("in use")

    os.chmod(path, 0o444)
    monkeypatch.setattr(module.os, "replace", refuse)
    with pytest.raises(PermissionError, match="in use"):
        replace_file(path, b"x")
    os.chmod(path, 0o644)
    assert path.read_bytes() == b"hello" and len(os.listdir(source)) == 4


def test_the_suite_writes_only_what_is_edited():
    workspace = SUITE.datasets["small"]()
    copied, linked = (variant.run(workspace) for variant in SUITE.variants)
    assert SUITE.equivalent(copied, linked)
    assert linked.report.copied_bytes == 14
    assert copied.report.copied_bytes == 14 + (4 << 20)
    linked.path.joinpath("extra").write_bytes(b"x")
    assert not SUITE.equivalent(copied, linked)
    workspace.remove()
