import random
import sqlite3
import threading

import pytest

from velopt.reliability.deterministic_run_log import PositionGone, ResumableLog, UnknownRun
from velopt.reliability.deterministic_run_log.baseline import stream_directly


class Clock:
    def __init__(self):
        self.now = 1_000.0

    def __call__(self):
        return self.now


@pytest.fixture
def clock():
    return Clock()


@pytest.fixture
def path(tmp_path):
    return tmp_path / "runs.db"


@pytest.fixture
def log(path, clock):
    with ResumableLog(path, max_chars=1000, keep_seconds=600, lost_after=30, clock=clock) as log:
        yield log


def pieces_of(path):
    db = sqlite3.connect(path)
    try:
        return [text for (text,) in db.execute("SELECT text FROM pieces ORDER BY run, start")]
    finally:
        db.close()


@pytest.mark.parametrize("piece_chars", [1, 7, 10_000])
def test_a_reader_can_resume_at_every_position(log, piece_chars):
    pick = random.Random(piece_chars)
    alphabet = ["a", "ü", "漢", "😀", "\n", "\0", "'"]
    words = ["".join(pick.choices(alphabet, k=pick.randint(0, 9))) for _ in range(60)]
    with log.start("r", piece_chars=piece_chars) as writer:
        for word in words:
            writer.write(word)
    text = "".join(words)
    for position in range(len(text) + 1):
        part = log.read("r", position)
        assert (part.text, part.position, part.state) == (text[position:], len(text), "finished")


def test_parts_read_while_the_run_goes_on_add_up(log):
    received, position = "", 0
    with log.start("r", piece_chars=5) as writer:
        for number in range(100):
            writer.write(str(number))
            if number % 3 == 0:
                part = log.read("r", position)
                assert part.state == "running" and not part.ended
                received, position = received + part.text, part.position
    part = log.read("r", position)
    assert received + part.text == "".join(map(str, range(100))) and part.ended


def test_several_readers_and_another_process_follow_one_run(log, path, clock):
    started, texts = threading.Barrier(5), {}
    writer = log.start("r", piece_chars=8)

    def follow(name, source, begin):
        started.wait(10)
        parts = list(source.follow("r", begin, poll=0.001))
        assert [part.ended for part in parts] == [False] * (len(parts) - 1) + [True]
        texts[name] = "".join(part.text for part in parts)

    with ResumableLog(path, clock=clock) as other:
        readers = [
            threading.Thread(target=follow, args=(n, source, 0))
            for n, source in enumerate([log, log, other, other])
        ]
        for reader in readers:
            reader.start()
        started.wait(10)
        for number in range(200):
            writer.write(f"{number},")
        writer.finish()
        for reader in readers:
            reader.join(20)
            assert not reader.is_alive()
    whole = "".join(f"{number}," for number in range(200))
    assert texts == dict.fromkeys(range(4), whole)


def test_small_pieces_are_collected_by_size_and_by_age(log, path, clock):
    writer = log.start("r", piece_chars=10, piece_seconds=2)
    for _ in range(25):
        writer.write("x")
    assert pieces_of(path) == ["x" * 10] * 2
    clock.now += 2
    writer.write("y")
    assert pieces_of(path)[-1] == "xxxxxy"
    writer.write("z")
    assert log.read("r").position == 26
    writer.beat()
    assert log.read("r").text.endswith("z")
    writer.finish()
    writer.finish()
    with pytest.raises(ValueError, match="ended"):
        writer.write("more")


def test_a_silent_producer_is_lost_and_not_finished(log, clock):
    writer = log.start("r", piece_chars=1)
    writer.write("abc")
    clock.now += 30
    assert log.read("r").state == "running"
    clock.now += 0.1
    assert log.read("r").state == "lost"
    assert [part.state for part in log.follow("r")] == ["lost"]
    writer.beat()  # it was only slow
    assert log.read("r").state == "running"
    writer.finish()
    clock.now += 100
    assert log.read("r").state == "finished"


def test_an_exception_of_the_producer_marks_the_run_as_failed(log):
    with pytest.raises(ZeroDivisionError), log.start("r") as writer:
        writer.write("half")
        raise ZeroDivisionError
    part = log.read("r")
    assert (part.text, part.state) == ("half", "failed")


@pytest.mark.parametrize("size", [10, 70, 999, 5000])
def test_a_run_is_bounded_and_says_what_is_gone(log, path, size):
    text = "".join(chr(97 + n % 26) for n in range(5000))
    with log.start("r", piece_chars=size) as writer:
        for start in range(0, 5000, size):
            writer.write(text[start : start + size])
    assert log.read("r", 4000).text == text[4000:]
    assert log.read("r", 5000).text == ""
    for position in (0, 3999):
        with pytest.raises(PositionGone, match="4000"):
            log.read("r", position)
    assert sum(map(len, pieces_of(path))) < 1000 + size
    for position in (-1, 5001):
        with pytest.raises(ValueError):
            log.read("r", position)


def test_runs_expire_and_leave_nothing_behind(log, path, clock):
    old = log.start("old", piece_chars=1)
    old.write("text")
    clock.now += 500
    log.start("new").finish()
    assert log.read("old").text == "text"
    clock.now += 101
    with pytest.raises(UnknownRun):
        log.read("old")
    log.start("newer", piece_chars=1).write("other")
    assert pieces_of(path) == ["other"]
    old.write("more")  # its run is gone: not an error for the producer
    assert isinstance(old.broken, UnknownRun) and pieces_of(path) == ["other"]
    old.finish()


def test_a_failing_log_does_not_stop_the_producer_and_catches_up(log, path, clock):
    writer = log.start("r", piece_chars=1)
    writer.write("a")
    blocker = sqlite3.connect(path, isolation_level=None)
    try:
        log._db.execute("PRAGMA busy_timeout = 0")
        blocker.execute("BEGIN IMMEDIATE")
        attempts = []
        log._db.set_trace_callback(attempts.append)
        for letter in "bcdefgh":
            writer.write(letter)
        assert isinstance(writer.broken, sqlite3.OperationalError)
        assert len(attempts) <= 2  # only the first write tried, the others did not wait for it
        clock.now += 6
        writer.write("i")
        assert writer.broken is not None
        blocker.execute("COMMIT")
        clock.now += 6
        writer.write("j")
    finally:
        blocker.close()
    assert writer.broken is None and log.read("r").text == "abcdefghij"


def test_a_log_that_stays_broken_is_given_up(log):
    writer = log.start("r", piece_chars=1)
    log.close()
    for _ in range(50):
        writer.write("x" * 100)
    writer.beat()
    writer.finish()
    assert isinstance(writer.broken, sqlite3.Error) and writer._waiting == []


def test_text_that_cannot_be_stored_is_no_error_for_the_producer(log):
    writer = log.start("r", piece_chars=1)
    writer.write("good")
    writer.write("\ud800")
    writer.write("later")
    assert isinstance(writer.broken, UnicodeEncodeError)
    assert log.read("r").text == "good"
    log.start("other", piece_chars=1).write("the log itself still works")
    assert log.read("other").text


def test_wrong_calls_are_refused(log, path):
    log.start("r")
    with pytest.raises(ValueError, match="exists"):
        log.start("r")
    with pytest.raises(UnknownRun):
        log.read("nobody")
    with pytest.raises(UnknownRun):
        next(log.follow("nobody"))
    for options in ({"piece_chars": 0}, {"piece_seconds": -1}):
        with pytest.raises(ValueError):
            log.start("s", **options)
    for options in ({"max_chars": 0}, {"keep_seconds": 0}, {"lost_after": 0}):
        with pytest.raises(ValueError):
            ResumableLog(path, **options)
    with pytest.raises(sqlite3.Error):
        ResumableLog(path.parent / "missing" / "runs.db")


def test_follow_waits_between_empty_reads(log):
    writer, waits = log.start("r", piece_chars=1), []

    def sleep(seconds):
        waits.append(seconds)
        if len(waits) == 3:
            writer.write("now")
            writer.finish()

    parts = list(log.follow("r", poll=0.5, sleep=sleep))
    assert waits == [0.5] * 3 and [part.text for part in parts] == ["now"]


def test_the_usual_way_makes_everything_again():
    done = stream_directly(lambda: ["a", "b", "c", "d"], [1, 3])
    assert (done.text, done.produced) == ("abcd", 1 + 3 + 4)
