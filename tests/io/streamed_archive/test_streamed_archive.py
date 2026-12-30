import io
import os
import random
import zipfile

import pytest

from velopt.io.streamed_archive import SourceChanged, iter_zip
from velopt.io.streamed_archive.baseline import zip_whole


def contents(archive):
    with zipfile.ZipFile(io.BytesIO(archive)) as opened:
        assert opened.testzip() is None
        return {info.filename: opened.read(info) for info in opened.infolist()}


def methods(archive):
    with zipfile.ZipFile(io.BytesIO(archive)) as opened:
        return {info.filename: info.compress_type for info in opened.infolist()}


@pytest.mark.parametrize("block", [1, 1000, 1 << 16])
def test_same_members_as_an_archive_made_in_memory(tmp_path, block):
    pick, expected, members = random.Random(3), {}, []
    for number, size in enumerate([0, 1, 999, 1000, 1001, 5000]):
        for ending in ("txt", "png"):
            data = pick.randbytes(size)
            name = f"folder/{number} ş.{ending}"
            path = tmp_path / f"{number}.{ending}"
            path.write_bytes(data)
            expected[name] = data
            members.append((name, path if number % 2 else str(path)))
    archive = b"".join(iter_zip(members, block=block))
    assert contents(archive) == contents(zip_whole(members)) == expected
    assert list(contents(archive)) == [name for name, _ in members]


def test_members_from_iterables():
    pieces = [b"a", b"", b"bc" * 50_000]
    archive = b"".join(iter_zip((name, iter(pieces)) for name in ("x.txt", "y.jpg")))
    assert contents(archive) == {"x.txt": b"".join(pieces), "y.jpg": b"".join(pieces)}


def test_no_members():
    assert contents(b"".join(iter_zip([]))) == {}


def test_what_is_compressed_already_is_stored():
    members = [("a.JPG", [bytes(9999)]), ("a.txt", [bytes(9999)]), ("noending", [bytes(9999)])]
    assert methods(b"".join(iter_zip(members))) == {
        "a.JPG": zipfile.ZIP_STORED,
        "a.txt": zipfile.ZIP_DEFLATED,
        "noending": zipfile.ZIP_DEFLATED,
    }
    everything = b"".join(iter_zip(members, stored=()))
    assert set(methods(everything).values()) == {zipfile.ZIP_DEFLATED}


def test_it_sends_while_it_reads():
    taken = 0

    def source():
        nonlocal taken
        pick = random.Random(1)
        for _ in range(200):
            taken += 1000
            yield pick.randbytes(1000)

    sent, most_behind = 0, 0
    for piece in iter_zip([("a.bin", source())], block=5000):
        assert len(piece) < 25_000
        sent += len(piece)
        most_behind = max(most_behind, taken - sent)
    assert sent > 200_000 and most_behind < 50_000


def test_members_are_opened_in_their_turn(tmp_path):
    (tmp_path / "a").write_bytes(random.Random(1).randbytes(100_000))
    pieces = iter_zip([("a", tmp_path / "a"), ("b", tmp_path / "missing")], block=1000)
    assert next(pieces)
    with pytest.raises(FileNotFoundError):
        list(pieces)


def append(path):
    with open(path, "ab") as file:
        file.write(b"more")


def cut(path):
    os.truncate(path, 60_000)


def touch(path):
    os.utime(path, ns=(1, 1))


@pytest.mark.parametrize("change", [append, cut, touch])
def test_a_file_that_changes_is_noticed(tmp_path, change):
    path = tmp_path / "a.png"
    path.write_bytes(random.Random(1).randbytes(100_000))
    received = b""
    with pytest.raises(SourceChanged):
        for number, piece in enumerate(iter_zip([("a.png", path)], block=5000)):
            received += piece
            if number == 5:
                change(path)
    with pytest.raises(zipfile.BadZipFile):
        contents(received)


def test_stopping_early_closes_the_file(tmp_path):
    path = tmp_path / "a.png"
    path.write_bytes(bytes(100_000))
    pieces = iter_zip([("a.png", path)], block=1000)
    next(pieces)
    pieces.close()
    path.unlink()  # Windows refuses this while the file is open
    assert not path.exists()


def test_an_error_in_a_source_leaves_no_complete_archive():
    def broken():
        yield bytes(10)
        raise RuntimeError("source failed")

    received = []
    with pytest.raises(RuntimeError):
        for piece in iter_zip([("a", [b"fine"]), ("b", broken())], block=1):
            received.append(piece)
    with pytest.raises(zipfile.BadZipFile):
        contents(b"".join(received))


@pytest.mark.parametrize(
    "name", ["", "/a", "..", "a/../b", "../a", "a\\b", "C:/a", "c:a", "folder/", "/"]
)
def test_names_that_are_refused(name):
    with pytest.raises(ValueError, match="not a usable name"):
        list(iter_zip([(name, [b""])]))


def test_other_wrong_arguments():
    with pytest.raises(ValueError, match="two members"):
        list(iter_zip([("a", [b""]), ("a", [b""])]))
    with pytest.raises(ValueError):
        list(iter_zip([], block=0))
