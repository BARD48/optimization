import gzip
import io
import mmap
import os
import random
import re
import sys
import tempfile
import zipfile

import pytest

from velopt.memory.mapped_spool import baseline, mapped_body
from velopt.memory.mapped_spool.benchmark import SUITE


def spooled(content, threshold=100):
    file = tempfile.SpooledTemporaryFile(max_size=threshold)  # noqa: SIM115
    file.write(content)
    return file


@pytest.mark.parametrize("size", [0, 1, 99, 100, 101, 4095, 4096, 4097, 70_000])
def test_the_content_is_what_read_gives(size):
    content = random.Random(size).randbytes(size)
    with spooled(content) as file:
        file.seek(size // 2)
        with mapped_body(file) as body:
            assert bytes(body.view) == baseline.whole_body(file) == content
            assert body.mapped is (size > 100)
            assert body.view.readonly
        assert file.tell() == size // 2
        assert file.read() == content[size // 2 :]


def test_an_empty_file_on_disk_and_unflushed_writes():
    with tempfile.TemporaryFile() as file:
        with mapped_body(file) as body:
            assert bytes(body.view) == b"" and not body.mapped
        file.write(b"still in the buffer")
        with mapped_body(file) as body:
            assert bytes(body.view) == b"still in the buffer" and body.mapped


def test_bytesio_is_used_as_it_is():
    file = io.BytesIO()
    file.write(b"abc")
    with mapped_body(file) as body:
        assert bytes(body.view) == b"abc" and not body.mapped
    file.write(b"d")  # the buffer is free again
    assert file.getvalue() == b"abcd"


def test_the_reader_behaves_like_a_file():
    content = random.Random(1).randbytes(10_000)
    with spooled(content) as file, mapped_body(file) as body:
        ours, usual, draw = body.reader(), io.BytesIO(content), random.Random(2)
        for _ in range(300):
            whence = draw.choice([os.SEEK_SET, os.SEEK_CUR, os.SEEK_END])
            offset = draw.randrange(-50, 500) if whence else draw.randrange(12_000)
            try:
                position = ours.seek(offset, whence)
            except ValueError:
                continue
            usual.seek(position)
            size = draw.choice([-1, 0, 1, 700])
            assert ours.read(size) == usual.read(size)
        with pytest.raises(ValueError):
            ours.seek(-1)


def test_the_position_of_a_buffered_file_on_disk_stays(tmp_path):
    content = random.Random(8).randbytes(50_000)
    path = tmp_path / "body"
    path.write_bytes(content)
    with open(path, "rb") as file:
        assert file.read(10) == content[:10]  # the buffer now holds more than was read
        with mapped_body(file):
            assert file.read(10) == content[10:20]
        assert file.tell() == 20
        assert file.read() == content[20:]


def test_zipfile_and_re_work_on_it():
    with spooled(b"") as file:
        with zipfile.ZipFile(file, "w") as archive:
            archive.writestr("a", b"needle" * 100)
        with mapped_body(file) as body:
            assert body.mapped
            with zipfile.ZipFile(body.reader()) as archive:
                assert archive.read("a") == b"needle" * 100
            assert len(re.findall(b"needle", body.view)) == 100


def test_the_mapping_is_closed_and_the_view_released():
    with spooled(b"x" * 500) as file:
        with mapped_body(file) as body:
            mapping = body.view.obj
            assert isinstance(mapping, mmap.mmap)
        assert mapping.closed
        with pytest.raises(ValueError):
            bytes(body.view)


def test_a_held_slice_is_reported_and_stays_valid():
    with spooled(b"x" * 500) as file:
        with pytest.raises(BufferError, match="still held"), mapped_body(file) as body:
            kept = body.view[:3]
        assert bytes(kept) == b"xxx"
        mapping = kept.obj
        kept.release()
        mapping.close()


def test_an_error_in_the_block_is_not_replaced():
    with spooled(b"x" * 500) as file:
        with pytest.raises(KeyError), mapped_body(file) as body:
            kept = body.view[:3]
            raise KeyError("work failed")
        kept.release()
        with pytest.raises(KeyError), mapped_body(file) as body:
            mapping = body.view.obj
            raise KeyError
        assert mapping.closed


def test_a_held_slice_of_a_body_in_memory_blocks_writing():
    file = io.BytesIO()
    file.write(b"abc")
    with mapped_body(file) as body:
        kept = body.view[:1]
    with pytest.raises(BufferError):
        file.write(b"more than before")
    kept.release()
    file.write(b"more than before")


def test_the_file_may_be_closed_inside_the_block():
    file = spooled(b"y" * 500)
    with mapped_body(file) as body:
        file.close()
        assert bytes(body.view) == b"y" * 500


def test_delete_and_truncate_follow_the_system(tmp_path):
    path = tmp_path / "body"
    path.write_bytes(b"z" * 10_000)
    with open(path, "r+b") as file, mapped_body(file) as body:
        if sys.platform == "win32":
            with pytest.raises(OSError):
                file.truncate(1)
            with pytest.raises(PermissionError):
                path.unlink()
        else:
            path.unlink()  # truncation is not tried: reading past the end would kill the process
        assert bytes(body.view) == b"z" * 10_000


def test_what_cannot_be_mapped_is_refused(tmp_path):
    with pytest.raises(TypeError), mapped_body(io.StringIO("a")):
        pass
    with (
        tempfile.SpooledTemporaryFile(mode="w+") as text_file,
        pytest.raises(TypeError),
        mapped_body(text_file),
    ):
        pass
    with (
        gzip.open(tmp_path / "a.gz", "wb") as compressed,
        pytest.raises(TypeError),
        mapped_body(compressed),
    ):
        pass
    end_read, end_write = os.pipe()
    with (
        open(end_read, "rb") as pipe,
        open(end_write, "wb"),
        pytest.raises(ValueError),
        mapped_body(pipe),
    ):
        pass


@pytest.mark.parametrize("size", ["small", "medium", "needs-bytes"])
def test_the_benchmark_variants_agree(size):
    spec = SUITE.datasets[size]()
    found = []
    for variant in SUITE.variants:
        upload = variant.setup(spec)
        try:
            found.append(variant.run(upload))
        finally:
            variant.teardown(upload)
    assert found[0] == found[1]
