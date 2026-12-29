import contextlib
import io
import json
import os
import random
import stat
import sys
import tarfile

import pytest

from velopt.io.staged_tree import StageError, pack_tree, tree_for, unpack_tree
from velopt.io.staged_tree.benchmark import SUITE


def make(root, files):
    for name, content in files.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)


def contents(root):
    return {p.relative_to(root).as_posix(): p.read_bytes() for p in root.rglob("*") if p.is_file()}


def archive(members, *, end=True, files=None, size=None):
    """A stream made by hand: ``(name, content, type)`` triples and a matching end record."""
    out = io.BytesIO()
    with tarfile.open(fileobj=out, mode="w", format=tarfile.PAX_FORMAT) as tar:
        for name, content, kind in members:
            info = tarfile.TarInfo(name)
            info.type, info.size, info.linkname = kind, len(content), "elsewhere"
            tar.addfile(info, io.BytesIO(content))
        if end:
            plain = [c for _, c, kind in members if kind == tarfile.REGTYPE]
            facts = {
                "revision": "",
                "files": len(plain) if files is None else files,
                "bytes": sum(map(len, plain)) if size is None else size,
                "left_out": {},
            }
            body = json.dumps(facts).encode()
            info = tarfile.TarInfo(".staged-tree-end")
            info.size = len(body)
            tar.addfile(info, io.BytesIO(body))
    return [out.getvalue()]


def refused(chunks, tmp_path, match=None, **limits):
    parent = tmp_path / "work"
    parent.mkdir(exist_ok=True)
    with pytest.raises(StageError, match=match), unpack_tree(chunks, parent=parent, **limits):
        pytest.fail("a refused stream must not reach the block")
    assert list(parent.iterdir()) == []


@pytest.mark.parametrize("seed", range(4))
def test_the_copy_is_what_was_there(tmp_path, seed):
    draw = random.Random(seed)
    source = tmp_path / "source"
    source.mkdir()
    sizes = [0, 1, 511, 512, 513, 5000, 70_000]
    make(
        source,
        {
            f"d{draw.randrange(4)}/{'é' * draw.randrange(3)}f{n}": draw.randbytes(
                draw.choice(sizes)
            )
            for n in range(30)
        }
        | {"x" * 90 + "/" + "y" * 120: b"long name"},
    )
    (source / "empty").mkdir()
    chunks = list(pack_tree(source, revision="r7", chunk_size=1000))
    assert max(map(len, chunks)) < 2 * 1000 + 4096 and len(chunks) > 10
    with unpack_tree(chunks) as tree:
        assert contents(tree.root) == contents(source)
        assert (tree.root / "empty").is_dir()
        assert tree.staged and tree.revision == "r7" and tree.files == len(contents(source))
        assert tree.bytes == sum(map(len, contents(source).values()))
        assert tree.left_out == {}
    assert not tree.root.exists()


def test_what_is_left_out_is_counted(tmp_path):
    make(
        tmp_path,
        {
            "a.py": b"1",
            "a.pyc": bytes(5),
            "node_modules/x/y.js": bytes(10),
            "node_modules/z": bytes(20),
            "data.bin": bytes(2000),
            "build": b"a file of that name stays",
        },
    )
    with unpack_tree(pack_tree(tmp_path, max_file_bytes=1000)) as tree:
        assert sorted(contents(tree.root)) == ["a.py", "build"]
        out = {rule: (o.files, o.bytes) for rule, o in tree.left_out.items()}
        assert out == {"node_modules/": (2, 30), "*.pyc": (1, 5), "too large": (1, 2000)}


@pytest.mark.skipif(sys.platform == "win32", reason="needs links and names Windows lacks")
def test_links_pipes_and_unportable_names(tmp_path):
    source = tmp_path / "source"
    make(source, {"real": b"abc", "a:b": b"1"})
    make(tmp_path, {"outside": b"secret"})
    (source / "inner").symlink_to("real")
    (source / "outer").symlink_to(tmp_path / "outside")
    (source / "folder").symlink_to(tmp_path, target_is_directory=True)
    os.mkfifo(source / "pipe")
    with unpack_tree(pack_tree(source)) as tree:
        assert contents(tree.root) == {"real": b"abc", "inner": b"abc"}
        assert {rule: o.files for rule, o in tree.left_out.items()} == {
            "link": 2,
            "special": 1,
            "unportable name": 1,
        }


@pytest.mark.skipif(sys.platform == "win32", reason="the execute bit is a POSIX thing")
def test_the_execute_bit_survives(tmp_path):
    make(tmp_path, {"run": b"#!/bin/sh\n"})
    (tmp_path / "run").chmod(0o755)
    with unpack_tree(pack_tree(tmp_path)) as tree:
        assert (tree.root / "run").stat().st_mode & stat.S_IXUSR


def test_a_stream_cut_anywhere_is_an_error(tmp_path):
    make(tmp_path / "source", {"a": bytes(600), "b/c": b"x" * 100, "d": b""})
    whole = b"".join(pack_tree(tmp_path / "source"))
    complete = len(whole) - 1024  # the two closing blocks carry nothing
    for length in [*range(0, complete, 256), complete - 512]:
        refused([whole[:length]], tmp_path)


def test_an_error_of_the_source_passes_and_leaves_nothing(tmp_path):
    closed = []

    def broken():
        try:
            make(tmp_path / "source", {"a": bytes(100_000)})
            yield next(pack_tree(tmp_path / "source", chunk_size=4096))
            raise ConnectionError("gone")
        finally:
            closed.append(True)

    (tmp_path / "work").mkdir()
    with pytest.raises(ConnectionError), unpack_tree(broken(), parent=tmp_path / "work"):
        pass
    assert closed and list((tmp_path / "work").iterdir()) == []


@pytest.mark.parametrize(
    "name",
    ["/abs", "../up", "a/../../up", "C:/x", "a\\..\\b", "a//b", "./a", "NUL", "a.", "a:stream"],
)
def test_unsafe_names_are_refused(tmp_path, name):
    refused(archive([(name, b"x", tarfile.REGTYPE)]), tmp_path, "unsafe")
    assert not (tmp_path / "up").exists()


@pytest.mark.parametrize(
    "kind", [tarfile.SYMTYPE, tarfile.LNKTYPE, tarfile.CHRTYPE, tarfile.BLKTYPE, tarfile.FIFOTYPE]
)
def test_links_and_devices_are_refused(tmp_path, kind):
    refused(archive([("a", b"", kind)]), tmp_path, "not a plain")


def test_double_names_and_wrong_ends_are_refused(tmp_path):
    one = ("a", b"x", tarfile.REGTYPE)
    refused(archive([one, one]), tmp_path, "two members")
    refused(archive([one, ("a/b", b"", tarfile.REGTYPE)]), tmp_path, "two members")
    refused(archive([one], end=False), tmp_path, "end record")
    refused(archive([one], files=2), tmp_path, "does not hold")
    refused(archive([one], size=9), tmp_path, "does not hold")
    refused([b"not a tar file" * 100], tmp_path)
    refused([], tmp_path)


@pytest.mark.parametrize(
    "record",
    [
        b"\xff\xfe",
        b"{",
        b"[]",
        b"7",
        b"{}",
        b'{"files": 0, "bytes": 0, "revision": "", "left_out": 3}',
        b'{"files": 0, "bytes": 0, "revision": "", "left_out": {"a": 1}}',
        b'{"files": 0, "bytes": 0, "revision": "", "left_out": {"a": [1, 2, 3]}}',
    ],
)
def test_a_damaged_end_record_is_a_damaged_stream(tmp_path, record):
    out = io.BytesIO()
    with tarfile.open(fileobj=out, mode="w", format=tarfile.PAX_FORMAT) as tar:
        info = tarfile.TarInfo(".staged-tree-end")
        info.size = len(record)
        tar.addfile(info, io.BytesIO(record))
    refused([out.getvalue()], tmp_path, "cut or damaged")


def test_damaged_bytes_give_no_other_error(tmp_path):
    make(tmp_path / "source", {"a": b"x" * 700, "é" * 60 + "/b": b"y"})
    whole = b"".join(pack_tree(tmp_path / "source"))
    draw = random.Random(1)
    for _ in range(300):
        damaged = bytearray(whole)
        for _ in range(draw.choice([1, 4])):
            damaged[draw.randrange(len(damaged))] = draw.randrange(256)
        # Content has no checksum of its own, so the tree may also come out.
        with (
            contextlib.suppress(StageError),
            unpack_tree([bytes(damaged)], parent=tmp_path, max_bytes=5000, max_files=9),
        ):
            pass
    assert [p.name for p in tmp_path.iterdir()] == ["source"]


@pytest.mark.parametrize("error", [KeyError("gone"), ValueError("gone"), TypeError("gone")])
def test_errors_of_the_source_keep_their_type(tmp_path, error):
    def broken():
        yield bytes(0)
        raise error

    with pytest.raises(type(error)) as caught, unpack_tree(broken(), parent=tmp_path):
        pass
    assert caught.value is error


def test_limits(tmp_path):
    members = [(f"f{n}", bytes(100), tarfile.REGTYPE) for n in range(5)]
    refused(archive(members), tmp_path, "bytes of content", max_bytes=499)
    refused(archive(members), tmp_path, "files and folders", max_files=4)
    with unpack_tree(archive(members), max_bytes=500, max_files=5) as tree:
        assert tree.files == 5

    def endless():
        yield b"".join(archive(members))
        while True:
            yield bytes(1 << 16)

    refused(endless(), tmp_path, "larger than the limits", max_bytes=500, max_files=5)


def test_the_folder_goes_after_an_error_in_the_block_and_with_read_only_files(tmp_path):
    make(tmp_path / "source", {"a/b": b"x"})
    with pytest.raises(KeyError), unpack_tree(pack_tree(tmp_path / "source")) as tree:
        (tree.root / "a" / "b").chmod(stat.S_IREAD)
        (tree.root / "a").chmod(stat.S_IREAD | stat.S_IEXEC)
        raise KeyError("tool failed")
    assert not tree.root.exists()


def test_a_file_that_changes_while_packed_is_an_error(tmp_path):
    (tmp_path / "a").write_bytes(bytes(10_000))
    chunks = pack_tree(tmp_path, chunk_size=1000)
    next(chunks)
    with open(tmp_path / "a", "ab") as file:
        file.write(b"more")
    with pytest.raises(StageError, match="grew"):
        list(chunks)


def test_local_trees_are_used_in_place(tmp_path):
    make(tmp_path, {"a": b"1", "node_modules/b": b"2"})

    def never():
        raise AssertionError("not needed")

    with tree_for(tmp_path, never, revision="r1") as tree:
        assert tree.root == tmp_path and not tree.staged and tree.revision == "r1"
    assert (tmp_path / "a").exists()
    with tree_for(None, lambda: pack_tree(tmp_path, revision="r2")) as tree:
        assert tree.staged and tree.revision == "r2" and tree.files == 1
    with pytest.raises(NotADirectoryError), tree_for(tmp_path / "a", never):
        pass
    with pytest.raises(NotADirectoryError):
        next(pack_tree(tmp_path / "a"))


@pytest.mark.parametrize("size", ["small", "two-of-many"])
def test_the_server_counts_the_round_trips(size):
    spec = SUITE.datasets[size]()
    seen = []
    for variant in SUITE.variants:
        world = variant.setup(spec)
        try:
            seen.append(variant.run(world))
        finally:
            variant.teardown(world)
    usual, ours = seen
    assert usual.digest == ours.digest and ours.requests == 1
    if size == "small":  # the top, src, three parts, and five files in each part
        assert usual.requests == 5 + 15
    else:
        assert usual.requests == 2 and ours.sent > 10 * usual.sent
