import threading
import weakref
import zlib
from itertools import accumulate

import pytest

from velopt.imaging.encode_pool import BoundedEncoder, baseline

WAIT = 10


class Page:
    def __init__(self, number):
        self.number = number


def made(count, lives=None, asked=None):
    """Pages 0, 1, 2... that note their birth and death."""

    def make(number):
        page = Page(number)
        if lives is not None:
            lives.append(1)
            weakref.finalize(page, lives.append, -1)
        return page

    for number in range(count):
        if asked is not None:
            asked.append(number)
        yield make(number)


def encoder_threads():
    return [t for t in threading.enumerate() if t.name.startswith("encoder")]


@pytest.fixture(autouse=True)
def no_thread_is_left():
    yield
    assert not encoder_threads()


@pytest.mark.parametrize("workers", [1, 2, 5])
@pytest.mark.parametrize("limit", [None, 1, 3, 50])
@pytest.mark.parametrize("count", [0, 1, 2, 30])
def test_the_results_are_those_of_inline_encoding_in_order(workers, limit, count):
    images = [bytes([n]) * (1000 + n * 37) for n in range(count)]
    expected = list(baseline.encode_inline(zlib.compress, images))
    with BoundedEncoder(zlib.compress, workers=workers, limit=limit) as encoder:
        assert list(encoder.encode_all(images)) == expected
        assert encoder.peak_images <= (workers + 1 if limit is None else limit)


@pytest.mark.parametrize("limit", [1, 2, 4])
def test_no_more_raw_images_than_the_limit_are_ever_alive(limit):
    lives = []
    with BoundedEncoder(lambda page: page.number, workers=3, limit=limit) as encoder:
        assert list(encoder.encode_all(made(40, lives))) == list(range(40))
    assert max(accumulate(lives)) <= limit
    assert sum(lives) == 0


def test_the_producer_is_not_asked_before_a_slot_is_free():
    gate, asked, result = threading.Event(), [], []

    def encode(page):
        assert gate.wait(WAIT)
        return page.number

    full = threading.Event()

    def pages():
        for page in made(10, asked=asked):
            if len(asked) == 3:
                full.set()
            yield page

    with BoundedEncoder(encode, workers=2, limit=3) as encoder:
        consumer = threading.Thread(target=lambda: result.extend(encoder.encode_all(pages())))
        consumer.start()
        assert full.wait(WAIT)
        consumer.join(0.05)  # it is blocked: nothing can finish, so nothing more is asked for
        assert consumer.is_alive() and asked == [0, 1, 2]
        gate.set()
        consumer.join(WAIT)
        assert not consumer.is_alive()
    assert result == asked == list(range(10))


def test_a_later_image_that_finishes_first_waits_for_its_turn():
    second_done = threading.Event()

    def encode(page):
        if page.number == 0:
            assert second_done.wait(WAIT)
        if page.number == 1:
            second_done.set()
        return page.number

    with BoundedEncoder(encode, workers=2, limit=2) as encoder:
        assert list(encoder.encode_all(made(4))) == [0, 1, 2, 3]


def test_the_images_are_produced_in_the_callers_thread():
    seen = set()

    def pages():
        for number in range(8):
            seen.add(threading.get_ident())
            yield number

    with BoundedEncoder(lambda n: threading.get_ident(), workers=2) as encoder:
        workers = set(encoder.encode_all(pages()))
    assert seen == {threading.get_ident()} and threading.get_ident() not in workers


def test_an_encoding_error_comes_in_its_place_and_frees_every_slot():
    lives = []

    def encode(page):
        if page.number == 5:
            raise ValueError("page 5 is broken")
        return page.number

    with BoundedEncoder(encode, workers=3, limit=4) as encoder:
        for _ in range(3):  # were slots lost, a later round would stall or exceed the limit
            got = []
            with pytest.raises(ValueError, match="page 5"):
                for number in encoder.encode_all(made(20, lives)):
                    got.append(number)
            assert got == [0, 1, 2, 3, 4]
        assert encoder._images == 0
        assert list(encoder.encode_all(made(5))) == [0, 1, 2, 3, 4]
    assert max(accumulate(lives)) <= 4 and sum(lives) == 0


def test_a_producer_error_comes_after_the_results_before_it():
    def pages():
        yield from (1, 2, 3)
        raise OSError("the document is damaged")

    got = []
    with BoundedEncoder(lambda n: n * 10, workers=2, limit=8) as encoder:
        with pytest.raises(OSError, match="damaged"):
            for value in encoder.encode_all(pages()):
                got.append(value)
        assert encoder._images == 0
    assert got == [10, 20, 30]


def test_an_interrupt_in_the_producer_is_not_held_back():
    def pages():
        yield 1
        raise KeyboardInterrupt

    with BoundedEncoder(lambda n: n, workers=1, limit=4) as encoder:
        with pytest.raises(KeyboardInterrupt):
            next(encoder.encode_all(pages()))
        assert encoder._images == 0


def test_ending_early_cancels_the_queue_and_waits_for_running_work():
    started, gate, encoded, lives = threading.Event(), threading.Event(), [], []

    def encode(page):
        if page.number > 0:
            started.set()
            assert gate.wait(WAIT)
        encoded.append(page.number)
        return page.number

    with BoundedEncoder(encode, workers=1, limit=5) as encoder:
        results = encoder.encode_all(made(100, lives))
        assert next(results) == 0
        assert started.wait(WAIT)
        threading.Timer(0.02, gate.set).start()
        results.close()
        assert encoded == [0, 1]  # page 1 was under way, pages 2 to 4 were cancelled
        assert encoder._images == 0 and sum(lives) == 0
        assert list(encoder.encode_all(made(3))) == [0, 1, 2]


def test_several_callers_share_one_encoder():
    results = {}
    with BoundedEncoder(lambda pair: pair, workers=2, limit=2) as encoder:

        def call(name):
            results[name] = list(encoder.encode_all((name, n) for n in range(50)))

        threads = [threading.Thread(target=call, args=(name,)) for name in range(4)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(WAIT)
        assert not any(thread.is_alive() for thread in threads)
    assert results == {name: [(name, n) for n in range(50)] for name in range(4)}


def test_closing_while_a_result_is_awaited_does_not_hang():
    encoder = BoundedEncoder(lambda page: page.number, workers=1, limit=3)
    results = encoder.encode_all(made(9))
    assert next(results) == 0
    encoder.close()
    with pytest.raises(RuntimeError, match="closed"):
        encoder.encode_all([])
    with pytest.raises(RuntimeError):
        list(results)


@pytest.mark.parametrize("options", [{"workers": 0}, {"limit": 0}, {"workers": -1, "limit": 3}])
def test_wrong_numbers_are_refused(options):
    with pytest.raises(ValueError, match="at least 1"):
        BoundedEncoder(zlib.compress, **options)
