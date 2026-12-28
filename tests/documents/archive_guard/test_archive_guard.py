import io
import random
import stat
import struct
import zipfile
import zlib

import pytest

from velopt.documents.archive_guard import (
    ArchiveError,
    ArchiveLimits,
    baseline,
    check_archive,
    extract_archive,
)

WIDE = ArchiveLimits(max_files=10**6, max_total=10**9, max_ratio=10**6)


def packed(*members, method=zipfile.ZIP_DEFLATED):
    """Members are ``(name or ZipInfo, data)``."""
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w", method) as archive:
        for name, data in members:
            archive.writestr(name, data)
    return output.getvalue()


def named(name):
    """An archive whose single member has exactly this name, whatever the library thinks of it."""
    raw = name.encode()
    data = packed(("x" * len(raw), b"data"))
    return data.replace(b"x" * len(raw), raw)


def judge(data, limits=WIDE):
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        return check_archive(archive, limits)


def files_in(folder):
    return {
        path.relative_to(folder).as_posix(): path.read_bytes()
        for path in folder.rglob("*")
        if path.is_file()
    }


def test_an_ordinary_archive_unpacks_as_with_the_library(tmp_path):
    noise = random.Random(1).randbytes(200_000)
    members = [
        ("readme.txt", b"hello"),
        ("folder/", b""),
        ("folder/deep/er/noise.bin", noise),
        ("empty.txt", b""),
        ("name with spaces, ünï ".strip() + ".txt", b"x" * 70_000),
        (".hidden", b"dot"),
        ("a.b.c", b"dots"),
    ]
    for method in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED):
        data = packed(*members, method=method)
        ours = extract_archive(io.BytesIO(data), tmp_path / f"ours{method}", WIDE)
        usual = baseline.extract_archive(io.BytesIO(data), tmp_path / f"usual{method}")
        assert files_in(tmp_path / f"ours{method}") == files_in(tmp_path / f"usual{method}")
        assert [path.name for path in ours] == [path.name for path in usual]
        assert ours[1].read_bytes() == noise


def test_a_path_is_accepted_and_the_file_is_free_afterwards(tmp_path):
    path = tmp_path / "upload.zip"
    path.write_bytes(packed(("a.txt", b"a")))
    assert extract_archive(path, tmp_path / "out") == [tmp_path / "out" / "a.txt"]
    path.unlink()


def test_the_limits_are_exact():
    data = packed(("a", b"a" * 300), ("b", b"b" * 700), method=zipfile.ZIP_STORED)
    assert judge(data, ArchiveLimits(max_files=2, max_total=1000, max_ratio=1)).total == 1000
    with pytest.raises(ArchiveError, match="2 members, 1 are allowed"):
        judge(data, ArchiveLimits(max_files=1))
    with pytest.raises(ArchiveError, match="1000 bytes unpacked, 999"):
        judge(data, ArchiveLimits(max_total=999))
    with pytest.raises(ArchiveError, match=r"more than 0\.5:1"):
        judge(data, ArchiveLimits(max_ratio=0.5))
    facts = judge(packed(("zeros", bytes(100_000))))
    exact = facts.total / facts.packed
    judge(packed(("zeros", bytes(100_000))), ArchiveLimits(max_ratio=exact))
    with pytest.raises(ArchiveError, match="would become"):
        judge(packed(("zeros", bytes(100_000))), ArchiveLimits(max_ratio=exact * 0.999))


def test_an_empty_archive_and_empty_files_are_fine(tmp_path):
    assert extract_archive(io.BytesIO(packed()), tmp_path / "none", ArchiveLimits(0, 0)) == []
    assert judge(packed(("empty", b""), method=zipfile.ZIP_STORED)).total == 0


@pytest.mark.parametrize(
    "name",
    [
        "../up",
        "a/../../up",
        "a/..",
        "..",
        ".",
        "./a",
        "/etc/passwd",
        "//server/share",
        "a//b",
        "C:/windows",
        "C:up",
        "..\\up",
        "a\\b",
        "\\\\server\\share",
        "file:stream",
        "nul",
        "a/CON",
        "Com1.txt",
        "aux .txt",
        "trailing.",
        "trailing ",
        "new\nline",
        "zero\0byte",
        "what?",
    ],
)
def test_unsafe_names_are_refused(tmp_path, name):
    data = named(name)
    with pytest.raises(ArchiveError, match="unsafe name"):
        judge(data)
    with pytest.raises(ArchiveError):
        extract_archive(io.BytesIO(data), tmp_path / "out", WIDE)
    assert files_in(tmp_path) == {}


@pytest.mark.parametrize("name", ["console", "a/b/c", "nullify.txt", "..a", "a..b", "...x", "çay"])
def test_unusual_but_harmless_names_are_kept(tmp_path, name):
    extract_archive(io.BytesIO(packed((name, b"data"))), tmp_path, WIDE)
    assert files_in(tmp_path) == {name: b"data"}


def test_links_encrypted_members_and_rare_methods_are_refused():
    link = zipfile.ZipInfo("link")
    link.external_attr = (stat.S_IFLNK | 0o777) << 16
    with pytest.raises(ArchiveError, match="link"):
        judge(packed((link, b"/etc/passwd")))
    data = bytearray(packed(("secret", b"data")))
    data[data.index(b"PK\x01\x02") + 8] |= 1
    with pytest.raises(ArchiveError, match="encrypted"):
        judge(bytes(data))
    data[data.index(b"PK\x01\x02") + 8] &= ~1
    data[data.index(b"PK\x01\x02") + 10] = 12
    with pytest.raises(ArchiveError, match="packing method"):
        judge(bytes(data))


@pytest.mark.filterwarnings("ignore:Duplicate name")
@pytest.mark.parametrize("second", ["a.txt", "A.TXT", "a.txt/"])
def test_a_name_that_appears_twice_is_refused(second):
    with pytest.raises(ArchiveError, match="twice"):
        judge(packed(("a.txt", b"1"), (second, b"" if second.endswith("/") else b"2")))


def test_members_that_share_their_packed_bytes_are_refused():
    data = bytearray(packed(("a", bytes(5000)), ("b", bytes(5000))))
    second = data.rindex(b"PK\x01\x02")
    assert judge(bytes(data)).files == 2
    data[second + 42 : second + 46] = bytes(4)  # both now begin where the first one does
    with pytest.raises(ArchiveError, match="overlap"):
        judge(bytes(data))


def restated(data, size, checksum=None):
    """Change the stated size (and checksum) of a single member, in both places."""
    data = bytearray(data)
    for signature, at in ((b"PK\x03\x04", 14), (b"PK\x01\x02", 16)):
        base = data.index(signature) + at
        if checksum is not None:
            data[base : base + 4] = struct.pack("<I", checksum)
        data[base + 8 : base + 12] = struct.pack("<I", size)
    return bytes(data)


@pytest.mark.parametrize("method", [zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED])
@pytest.mark.parametrize("stated", [0, 1, 99_999, 100_001, 10**8])
@pytest.mark.parametrize("matching", [False, True])
def test_a_member_that_lies_about_its_size_is_caught(tmp_path, method, stated, matching):
    content = random.Random(2).randbytes(1000) * 100
    checksum = zlib.crc32(content[:stated]) if matching else None
    data = restated(packed(("a/lie.bin", content), method=method), stated, checksum)
    assert judge(data).total == stated
    with pytest.raises(ArchiveError):
        extract_archive(io.BytesIO(data), tmp_path, WIDE)
    assert files_in(tmp_path) == {}


def test_no_more_than_the_stated_bytes_are_written(tmp_path, monkeypatch):
    """The limit holds on the disk, not only in the directory."""
    data = restated(packed(("bomb", bytes(5_000_000))), 1000)
    limits = ArchiveLimits(max_total=1000)
    assert judge(data, limits).total == 1000
    read = []
    original = zipfile.ZipExtFile.read

    def counting(self, size=-1):
        chunk = original(self, size)
        read.append(len(chunk))
        return chunk

    monkeypatch.setattr(zipfile.ZipExtFile, "read", counting)
    with pytest.raises(ArchiveError, match="larger than it states"):
        extract_archive(io.BytesIO(data), tmp_path, limits)
    assert sum(read) == 1001 and files_in(tmp_path) == {}


def test_a_damaged_archive_is_an_archive_error_and_leaves_nothing(tmp_path):
    good = packed(("first", b"first" * 100), ("second", random.Random(3).randbytes(5000)))
    broken = bytearray(good)
    broken[good.index(b"second") + 1000] ^= 0xFF
    for number, data in enumerate((b"", b"no zip", good[:-30], bytes(broken))):
        with pytest.raises(ArchiveError):
            extract_archive(io.BytesIO(data), tmp_path / str(number), WIDE)
    assert files_in(tmp_path) == {}


def test_existing_files_are_not_overwritten_and_earlier_ones_are_removed(tmp_path):
    (tmp_path / "b.txt").write_bytes(b"mine")
    data = packed(("a.txt", b"a"), ("b.txt", b"theirs"))
    with pytest.raises(FileExistsError):
        extract_archive(io.BytesIO(data), tmp_path)
    assert files_in(tmp_path) == {"b.txt": b"mine"}


def test_a_folder_with_content_is_refused(tmp_path):
    data = packed(("xx", b"data")).replace(b"xx", b"x/")
    with pytest.raises(ArchiveError, match="has content"):
        extract_archive(io.BytesIO(data), tmp_path, WIDE)


@pytest.mark.parametrize("options", [{"max_files": -1}, {"max_total": -1}, {"max_ratio": 0}])
def test_senseless_limits_are_refused(options):
    with pytest.raises(ValueError, match="limits"):
        ArchiveLimits(**options)
