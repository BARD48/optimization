import asyncio
import contextlib
import random

import pytest

from velopt.bench.virtual_time import run_virtual
from velopt.concurrency.pipelined_pieces import (
    Correction,
    CorrectionTooLate,
    Piece,
    PieceStream,
    baseline,
    sentence_end,
)


def run(main):
    return run_virtual(main, strict=True)


async def written(*parts):
    """Yields text and corrections, sleeps for numbers, raises errors."""
    for part in parts:
        if isinstance(part, int | float):
            await asyncio.sleep(part)
        elif isinstance(part, Exception):
            raise part
        else:
            yield part


class Stage:
    def __init__(self, seconds=1.0, cleanup=0.0):
        self.seconds, self.cleanup = seconds, cleanup
        self.began, self.cancelled = [], []
        self.running = self.peak = 0

    async def __call__(self, text):
        self.began.append((round(asyncio.get_running_loop().time() - 1000, 3), text))
        self.running += 1
        self.peak = max(self.peak, self.running)
        try:
            seconds = self.seconds
            await asyncio.sleep(seconds(text) if callable(seconds) else seconds)
        except asyncio.CancelledError:
            self.cancelled.append(text)
            await asyncio.sleep(self.cleanup)
            raise
        finally:
            self.running -= 1
        return text.upper()


async def collect(stream, *parts):
    return [piece async for piece in stream.over(written(*parts))]


@pytest.mark.parametrize(
    ("text", "end"),
    [
        ("", 0),
        ("   ", 0),
        ("No end", 0),
        ("One.", 0),
        ("One. ", 5),
        ("Pi is 3.14 or so", 0),
        ("Really?! Yes. ", 9),
        ('He said "no." Then', 14),
        ("  \n\nTitle\n\nText", 11),
        ("Wait… what", 6),
    ],
)
def test_where_a_sentence_ends(text, end):
    assert sentence_end(text) == end


def test_a_piece_starts_when_it_is_closed_and_the_rest_at_the_end():
    async def main():
        stage = Stage()
        pieces = await collect(
            PieceStream(stage, shortest=0), "One. ", 5, "Tw", 5, "o. Thr", 5, "ee"
        )
        assert stage.began == [(0, "One. "), (10, "Two. "), (15, "Three")]
        assert pieces == [Piece(t, t.upper()) for t in ("One. ", "Two. ", "Three")]

    run(main())


def test_results_come_in_the_order_of_the_text():
    async def main():
        stage = Stage(lambda text: 6 - len(text) / 2)
        pieces = await collect(PieceStream(stage, shortest=0), "A. Bbb. Ccccc. Dddddd.")
        assert [piece.text for piece in pieces] == ["A. ", "Bbb. ", "Ccccc. ", "Dddddd."]

    run(main())


def test_an_empty_source_has_no_pieces():
    async def main():
        assert await collect(PieceStream(Stage())) == []
        assert await collect(PieceStream(Stage()), "", "") == []

    run(main())


@pytest.mark.parametrize("in_flight", [1, 2, 5])
def test_the_bound_counts_finished_pieces_that_nobody_fetched(in_flight):
    async def main():
        stage = Stage(0.1)
        stream = PieceStream(stage, shortest=0, in_flight=in_flight)
        delivered = 0
        async for _ in stream.over(written("Yes. " * 20)):
            delivered += 1
            await asyncio.sleep(3)
            assert len(stage.began) - delivered <= in_flight
        assert delivered == 20 and stage.peak <= in_flight

    run(main())


def test_a_short_first_piece_goes_with_the_next_one():
    async def main():
        stage = Stage()
        await collect(PieceStream(stage, hold=2), "Oh. ", 1, "That is more than twenty. ", "No. ")
        assert stage.began == [(1, "Oh. That is more than twenty. "), (1, "No. ")]

    run(main())


def test_a_short_first_piece_does_not_wait_for_ever():
    async def main():
        stage = Stage()
        await collect(PieceStream(stage, hold=2), "Oh. ", 1, "Hm. And", 9, " this")
        assert stage.began == [(2, "Oh. Hm. "), (10, "And this")]
        stage = Stage()
        began = asyncio.get_running_loop().time() - 1000
        await collect(PieceStream(stage, hold=2), "Oh. ")  # the end is reason enough
        assert stage.began == [(began, "Oh. ")]

    run(main())


def test_a_correction_withdraws_what_was_not_delivered():
    async def main():
        stage = Stage(3)
        stream = PieceStream(stage, shortest=0)
        pieces = await collect(
            stream, "One. Two. Three. ", 1, Correction(5, "Zwei. "), 1, "Three. ", 9, "Four"
        )
        assert [piece.text for piece in pieces] == ["One. ", "Zwei. ", "Three. ", "Four"]
        assert stage.cancelled == ["Three. ", "Two. "] or stage.cancelled == ["Two. ", "Three. "]
        assert stage.began[3:] == [(1, "Zwei. "), (2, "Three. "), (11, "Four")]

    run(main())


def test_a_correction_inside_a_piece_and_one_at_a_border():
    async def main():
        stage = Stage(3)
        pieces = await collect(
            PieceStream(stage, shortest=0), "Good. Bad. ", Correction(8, "th. "), Correction(6)
        )
        assert [piece.text for piece in pieces] == ["Good. "]
        assert ("Bath. " in [text for _, text in stage.began]) == ("Bath. " in stage.cancelled)

    run(main())


def test_a_corrected_beginning_is_held_again():
    async def main():
        stage = Stage()
        await collect(
            PieceStream(stage, hold=2), "Oh. ", 1.5, Correction(0, "Ah. "), 1.5, "Well. ", 9
        )
        assert stage.began == [(3.5, "Ah. Well. ")]

    run(main())


def test_what_was_delivered_cannot_be_corrected():
    async def main():
        stage, seen = Stage(1), []
        source = written("One. Two. ", 1.5, Correction(2, "ly this. "), "More. ")
        with pytest.raises(CorrectionTooLate, match="5 characters were delivered"):
            async for piece in PieceStream(stage, shortest=0, in_flight=1).over(source):
                seen.append(piece.text)
        assert seen == ["One. "] and stage.cancelled == ["Two. "]

    run(main())


def test_a_correction_that_keeps_more_than_there_is():
    async def main():
        with pytest.raises(ValueError, match="cannot keep 9 of 4"):
            await collect(PieceStream(Stage()), "Four", Correction(9))

    run(main())


def test_an_error_of_the_stage_takes_the_place_of_its_piece():
    async def main():
        running, seen = set(), []

        async def stage(text):
            running.add(text)
            try:
                await asyncio.sleep(1 if text == "Bad. " else 5)
            finally:
                running.discard(text)
            if text == "Bad. ":
                raise OSError("stage")
            return text

        with pytest.raises(OSError, match="stage"):
            source = written("Good. Bad. Never. ", 100, "Later. ")
            async for piece in PieceStream(stage, shortest=0).over(source):
                seen.append(piece.text)
        assert seen == ["Good. "] and not running
        assert asyncio.get_running_loop().time() == pytest.approx(1005)

    run(main())


def test_an_error_of_the_source_comes_after_the_pieces_before_it():
    async def main():
        seen = []
        with pytest.raises(OSError, match="source"):
            source = written("One. Two. Thr", OSError("source"))
            async for piece in PieceStream(Stage(), shortest=0).over(source):
                seen.append(piece.text)
        assert seen == ["One. ", "Two. "]

    run(main())


def test_who_stops_reading_early_leaves_nothing_behind():
    async def main():
        stage, closed = Stage(1, cleanup=2), []

        async def source():
            try:
                for _ in range(1000):
                    yield "Again. "
                    await asyncio.sleep(0.5)
            finally:
                closed.append(True)

        async with contextlib.aclosing(PieceStream(stage, shortest=0).over(source())) as pieces:
            async for _ in pieces:
                break
        assert stage.running == 0 and closed == [True]

    run(main())


def test_nothing_new_starts_while_withdrawn_pieces_are_ending():
    async def main():
        stage = Stage(5, cleanup=3)
        stream = PieceStream(stage, shortest=0, in_flight=2)
        source = written("One. Two. Three. Four. ", 1, Correction(5, "Zwei. Drei. "), 1, OSError())
        reading = asyncio.create_task(anext(stream.over(source)))
        await asyncio.sleep(2)
        assert stage.running == 2 and len(stage.began) == 2  # "Two." still cleans up
        reading.cancel()
        with pytest.raises(asyncio.CancelledError):
            await reading
        assert stage.running == 0 and len(stage.began) == 2

    run(main())


def _script(pick):
    """Random parts and corrections, and the text they lead to."""
    text, parts = "", []
    for _ in range(pick.randrange(1, 60)):
        kind = pick.random()
        if kind < 0.75:
            part = "".join(pick.choices("ab .!\n", k=pick.randrange(6)))
            text += part
            parts.append(part)
        elif kind < 0.9:
            parts.append(pick.random())
        else:
            keep = pick.randrange(len(text) + 1)
            part = "".join(pick.choices("cd .", k=pick.randrange(4)))
            text = text[:keep] + part
            parts.append(Correction(keep, part))
    return text, parts


@pytest.mark.parametrize("seed", range(5))
def test_the_pieces_are_always_the_whole_text(seed):
    async def one(pick):
        text, parts = _script(pick)
        stage = Stage(lambda _: pick.choice((0, 0.1, 1, 40)))
        in_flight = pick.randrange(1, 4)
        stream = PieceStream(stage, in_flight=in_flight, shortest=pick.randrange(8), hold=0.5)
        seen = []
        try:
            async for piece in stream.over(written(*parts)):
                assert piece.text and piece.result == piece.text.upper()
                seen.append(piece.text)
        except CorrectionTooLate:
            assert seen
        else:
            assert "".join(seen) == text
        assert stage.peak <= in_flight and stage.running == 0

    async def main():
        for number in range(40):
            await one(random.Random(f"{seed} {number}"))

    run(main())


def test_the_usual_way_gives_the_same_pieces():
    async def main():
        parts = ("One. Two. ", 1, Correction(5, "Zwei. "), "Three")
        usual = [piece async for piece in baseline.whole_first(Stage(), written(*parts))]
        assert usual == await collect(PieceStream(Stage(), shortest=0), *parts)

    run(main())


@pytest.mark.parametrize("arguments", [{"in_flight": 0}, {"shortest": -1}, {"hold": -1}])
def test_wrong_arguments(arguments):
    with pytest.raises(ValueError, match="must hold"):
        PieceStream(Stage(), **arguments)
