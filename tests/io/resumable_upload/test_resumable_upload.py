import hashlib
import io
import random
import threading

import pytest

from velopt.io.resumable_upload import (
    UploadBusy,
    UploadError,
    UploadSession,
    WrongOffset,
    resume_upload,
)
from velopt.io.resumable_upload.baseline import upload_whole

DATA = random.Random(1).randbytes(100)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def session(folder, name="a", data=DATA, digest=True):
    return UploadSession(folder, name, size=len(data), sha256=sha(data) if digest else None)


def left_in(folder):
    return sorted(entry.name for entry in folder.iterdir())


class Line:
    """Breaks after so many bytes, once for each number given."""

    def __init__(self, target, breaks):
        self.target, self.breaks = target, list(breaks)
        self.sent = self.asked = 0

    def offset(self):
        self.asked += 1
        return self.target.offset()

    def append(self, offset, data):
        def carry():
            for byte in data:
                if self.breaks and self.breaks[0] == 0:
                    self.breaks.pop(0)
                    raise ConnectionResetError
                if self.breaks:
                    self.breaks[0] -= 1
                self.sent += 1
                yield bytes([byte])

        return self.target.append(offset, carry())


def no_pause(failures):
    return None


def test_a_break_at_every_byte(tmp_path):
    data = DATA[:40]
    for cut in range(len(data)):
        upload = session(tmp_path, data=data)
        line = Line(upload, [cut])
        resume_upload(io.BytesIO(data), len(data), line, part_bytes=15, pause=no_pause)
        assert upload.finish(tmp_path / "done").read_bytes() == data
        assert line.sent == len(data) and line.asked == 2
    assert left_in(tmp_path) == ["done"]


def test_starting_over_sends_more(tmp_path):
    lines = []

    def start():
        upload = session(tmp_path)
        upload.abort()
        lines.append(Line(session(tmp_path), [80] if not lines else []))
        return lines[-1]

    upload_whole(io.BytesIO(DATA), len(DATA), start, part_bytes=30)
    assert sum(line.sent for line in lines) == 180
    assert session(tmp_path).finish(tmp_path / "done").read_bytes() == DATA


def test_only_the_right_offset_is_taken(tmp_path):
    upload = session(tmp_path)
    assert upload.append(0, DATA[:10]) == 10
    for wrong in (0, 9, 11, -1):
        with pytest.raises(WrongOffset) as caught:
            upload.append(wrong, b"x")
        assert caught.value.offset == upload.offset() == 10
    assert upload.append(10, bytearray(DATA[10:])) == 100


@pytest.mark.parametrize("data", [DATA[60:] + b"!", [DATA[60:], b"!"], [b"x"] * 1000])
def test_a_part_that_is_too_long_is_cut_away(tmp_path, data):
    upload = session(tmp_path)
    upload.append(0, DATA[:60])
    with pytest.raises(UploadError, match="beyond"):
        upload.append(60, iter(data) if isinstance(data, list) else data)
    assert upload.offset() == 60
    upload.append(60, DATA[60:])
    assert upload.finish(tmp_path / "done").read_bytes() == DATA


def test_a_restarted_server_goes_on(tmp_path):
    session(tmp_path).append(0, DATA[:33])
    again = session(tmp_path)
    assert again.offset() == 33
    with pytest.raises(UploadError, match="incomplete: 33 of 100"):
        again.finish(tmp_path / "done")
    again.append(33, DATA[33:])
    again.finish(tmp_path / "done")
    with pytest.raises(UploadError, match="finished"):
        again.offset()
    with pytest.raises(UploadError):
        UploadSession(tmp_path, "a", size=len(DATA)).finish(tmp_path / "other")
    session(tmp_path).append(0, DATA[:50])
    with pytest.raises(UploadError, match="already"):
        UploadSession(tmp_path, "a", size=49)


def test_a_wrong_digest_deletes_the_file(tmp_path):
    (tmp_path / "done").write_bytes(b"old")
    upload = session(tmp_path)
    upload.append(0, bytes(100))
    with pytest.raises(UploadError, match="digest"):
        upload.finish(tmp_path / "done")
    assert left_in(tmp_path) == ["done"] and (tmp_path / "done").read_bytes() == b"old"
    unchecked = session(tmp_path, digest=False)
    unchecked.append(0, bytes(100))
    unchecked.finish(tmp_path / "done")
    assert (tmp_path / "done").read_bytes() == bytes(100)
    loud = UploadSession(tmp_path, "b", size=100, sha256=sha(DATA).upper())
    loud.append(0, DATA)
    loud.finish(tmp_path / "done")


def test_an_empty_file(tmp_path):
    upload = session(tmp_path, data=b"")
    resume_upload(io.BytesIO(), 0, upload)
    assert upload.finish(tmp_path / "done").read_bytes() == b""


def test_uploads_at_the_same_time_stay_apart(tmp_path):
    barrier = threading.Barrier(4, timeout=5)

    def send(number):
        data = random.Random(number).randbytes(5000)
        upload = session(tmp_path, f"upload-{number}", data)
        barrier.wait()
        line = Line(upload, [number * 100, 700, 1])
        resume_upload(io.BytesIO(data), len(data), line, part_bytes=400, pause=no_pause)
        upload.finish(tmp_path / f"done-{number}")

    threads = [threading.Thread(target=send, args=(number,)) for number in range(4)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(5)
    assert left_in(tmp_path) == [f"done-{number}" for number in range(4)]
    for number in range(4):
        expected = random.Random(number).randbytes(5000)
        assert (tmp_path / f"done-{number}").read_bytes() == expected


def test_two_parts_of_one_upload_at_the_same_time_are_refused(tmp_path):
    upload, twin = session(tmp_path), session(tmp_path)

    def slow():
        yield DATA[:50]
        for call in (
            lambda: twin.append(0, b"x"),
            lambda: twin.finish(tmp_path / "done"),
            twin.abort,
        ):
            with pytest.raises(UploadBusy):
                call()
        session(tmp_path, "other").append(0, b"x")
        yield DATA[50:]

    assert upload.append(0, slow()) == 100
    assert twin.finish(tmp_path / "done").read_bytes() == DATA


def test_a_dead_line_ends_after_some_attempts(tmp_path):
    pauses = []
    line = Line(session(tmp_path), [10, 0, 20, 0, 0, 0, 0])
    with pytest.raises(ConnectionResetError):
        resume_upload(io.BytesIO(DATA), len(DATA), line, attempts=3, pause=pauses.append)
    assert line.target.offset() == 30
    assert pauses == [1, 1, 2, 1, 2]  # it starts to count again whenever there was progress


def test_a_client_that_lost_an_answer_asks_again(tmp_path):
    upload = session(tmp_path)

    class Deaf:
        """The part arrives, the answer does not."""

        lost = False
        offset = staticmethod(upload.offset)

        def append(self, offset, data):
            new = upload.append(offset, data)
            if not self.lost:
                self.lost = True
                raise TimeoutError
            return new

    resume_upload(io.BytesIO(DATA), len(DATA), Deaf(), part_bytes=40, pause=no_pause)
    assert upload.finish(tmp_path / "done").read_bytes() == DATA


def test_a_source_that_ends_early(tmp_path):
    with pytest.raises(UploadError, match="ends after 10 of 100"):
        resume_upload(io.BytesIO(DATA[:10]), 100, session(tmp_path))


@pytest.mark.parametrize("name", ["", "..", "a/b", "a\\b", "a.b", "x" * 101, "a\n", "A"])
def test_names_cannot_leave_the_folder(tmp_path, name):
    with pytest.raises(ValueError):
        UploadSession(tmp_path, name, size=1)
    assert not left_in(tmp_path)


def test_wrong_numbers(tmp_path):
    with pytest.raises(ValueError):
        UploadSession(tmp_path, "a", size=-1)
    for options in ({"part_bytes": 0}, {"attempts": 0}):
        with pytest.raises(ValueError):
            resume_upload(io.BytesIO(DATA), 100, session(tmp_path), **options)
