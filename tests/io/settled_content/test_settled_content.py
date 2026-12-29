import asyncio
import random
import re

import pytest

from velopt.bench.virtual_time import run_virtual
from velopt.io.settled_content import wait_for_settled
from velopt.io.settled_content.baseline import read_after_pause
from velopt.io.settled_content.benchmark import SUITE


class Page:
    """Shows ``states`` as time passes: pairs of (from which second on, text or exception)."""

    def __init__(self, *states, takes=0.0):
        self.states, self.takes, self.calls = states, takes, 0
        self.opened = None

    async def read(self):
        loop = asyncio.get_running_loop()
        if self.opened is None:
            self.opened = loop.time()
        self.calls += 1
        if self.takes:
            await asyncio.sleep(self.takes)
        passed = loop.time() - self.opened
        shown = [state for at, state in self.states if at <= passed + 1e-6][-1]
        if isinstance(shown, Exception):
            raise shown
        return shown


def run(page, **options):
    return run_virtual(wait_for_settled(page.read, **options), strict=True)


def loading(text):
    return text.startswith("Loading")


def test_placeholder_and_parts_are_passed_over():
    page = Page((0, "Loading"), (1.0, "one"), (1.2, "one two"), (1.4, "one two three"))
    result = run(page, busy=loading, same=3, interval=0.25)
    assert (result.text, result.settled, result.error) == ("one two three", True, None)
    assert result.readings == page.calls
    assert 1.9 <= result.seconds <= 2.3


def test_a_busy_page_that_does_not_change_is_never_settled():
    result = run(Page((0, "Loading the list")), busy=loading, timeout=3)
    assert not result.settled and result.text == "Loading the list"
    assert result.seconds <= 3


def test_busy_may_be_a_coroutine():
    answers = iter([True, True, False, False, False])

    async def busy(text):
        return next(answers)

    result = run(Page((0, "still")), busy=busy)
    assert result.settled and result.readings == 5


def test_too_little_text_is_not_settled():
    page = Page((0, "   \n  "), (1, " ab "), (2, "abcdef"))
    result = run(page, min_length=3)
    assert result.settled and result.text == "abcdef"
    assert not run(Page((0, "")), timeout=2).settled
    assert run(Page((0, "")), min_length=0).settled


def test_a_short_pause_in_the_middle_is_not_the_end():
    page = Page((0, "part"), (0.45, "part and the rest"))
    assert run(page, same=3, interval=0.25).text == "part and the rest"


def test_a_long_pause_in_the_middle_is_taken_for_the_end():
    """The limit of the technique, stated in the README."""
    states = ((0, "part"), (3, "part and the rest"))
    result = run(Page(*states), same=3, interval=0.25)
    assert result.settled and result.text == "part"
    assert run(Page(*states), same=14, interval=0.25).text == "part and the rest"


def test_no_state_shorter_than_the_span_is_ever_taken():
    draw = random.Random(4)
    for _ in range(300):
        same, interval = draw.randint(2, 5), draw.choice((0.1, 0.25))
        span = (same - 1) * interval
        states, at = [], 0.0
        for number in range(draw.randint(1, 6)):
            states.append((at, f"state {number}"))
            at += draw.uniform(0.01, span * 0.99)
        states.append((at, "final"))
        takes = draw.choice((0.0, 0.03, 0.4))
        result = run(Page(*states, takes=takes), same=same, interval=interval, timeout=at + 20)
        assert result.settled and result.text == "final", (states, same, interval, takes)


def ticking(page_seconds=30):
    return Page(*((n / 10, f"Report. Time {n}") for n in range(page_seconds * 10)))


def test_content_that_changes_for_ever_ends_at_the_limit():
    result = run(ticking(), timeout=4)
    assert not result.settled and result.seconds <= 4
    assert result.text.startswith("Report. Time ")


def test_a_normaliser_leaves_the_clock_out():
    result = run(ticking(), timeout=4, normalise=lambda text: re.sub(r"\d+", "", text))
    assert result.settled and result.readings == 3
    assert result.text != "Report. Time "  # the text is returned as read


def test_equal_length_is_not_equal_text():
    page = Page((0, "aaaa"), (0.3, "bbbb"), (0.55, "cccc"), (0.8, "dddd"))
    assert run(page).text == "dddd"


def test_half_a_character_does_not_break_the_signature():
    assert run(Page((0, "a\ud800b"))).settled


def test_one_error_does_not_end_the_wait_but_breaks_the_row():
    page = Page((0, "text"), (0.45, OSError("gone")), (0.7, "text"))
    result = run(page)
    assert result.settled and result.readings == 6 and result.error is None


def test_errors_in_a_row_are_raised():
    page = Page((0, OSError("gone")))
    with pytest.raises(OSError, match="gone"):
        run(page, max_errors=4)
    assert page.calls == 4


def test_an_error_of_busy_counts_as_an_error_of_the_reading():
    def busy(text):
        raise KeyError("no such element")

    with pytest.raises(KeyError):
        run(Page((0, "x")), busy=busy)


def test_the_last_error_is_reported_at_the_limit():
    page = Page((0, "seen"), (0.2, OSError("gone")))
    result = run(page, timeout=0.6, max_errors=10)
    assert not result.settled and result.text == "seen"
    assert isinstance(result.error, OSError)


def test_the_readers_own_time_counts_to_the_limit():
    page = Page((0, "slow"), takes=1.0)
    result = run(page, same=5, timeout=3)
    assert not result.settled and result.text == "slow"
    assert result.seconds <= 3 and page.calls == 3


def test_a_hanging_reader_is_cut_off():
    ended = []

    async def read():
        try:
            await asyncio.Event().wait()
        finally:
            ended.append(1)

    result = run_virtual(wait_for_settled(read, timeout=2), strict=True)
    assert (result.text, result.settled, result.readings) == ("", False, 1)
    assert result.seconds == pytest.approx(2) and ended == [1]


def test_a_time_out_of_the_reader_itself_is_an_error_like_any_other():
    with pytest.raises(TimeoutError):
        run(Page((0, TimeoutError())))


@pytest.mark.parametrize("takes", [0.0, 5.0])
def test_cancellation_passes_through(takes):
    async def main():
        page = Page((0, "a"), takes=takes)
        task = asyncio.create_task(wait_for_settled(page.read, same=1000, timeout=100))
        await asyncio.sleep(1)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        calls = page.calls
        await asyncio.sleep(10)
        assert page.calls == calls

    run_virtual(main(), strict=True)


def test_an_injected_clock_and_sleep_are_used():
    now, pauses = [0.0], []

    async def sleep(seconds):
        pauses.append(seconds)
        now[0] += seconds

    async def read():
        now[0] += 1
        return str(now[0])

    result = asyncio.run(
        wait_for_settled(read, clock=lambda: now[0], sleep=sleep, interval=0.5, timeout=6)
    )
    assert not result.settled and pauses == [0.5] * 3 and result.readings == 4


@pytest.mark.parametrize(
    "options",
    [
        {"same": 1},
        {"interval": 0},
        {"timeout": 0},
        {"timeout": float("nan")},
        {"max_errors": 0},
        {"min_length": -1},
    ],
)
def test_wrong_numbers(options):
    with pytest.raises(ValueError):
        run(Page((0, "x")), **options)


def test_the_baseline_takes_what_is_there():
    page = Page((0, "Loading"), (1, "done"))

    async def both():
        page.opened = asyncio.get_running_loop().time()
        early = await read_after_pause(page.read, 0.5)
        late = await read_after_pause(page.read, 1.0)
        return early, late

    assert run_virtual(both()) == ("Loading", "done")


def test_the_benchmarks_variants_agree():
    fixed, settled = SUITE.variants
    for name in ("small", "all_late"):
        data = SUITE.datasets[name]()[:25]
        expected, result = fixed.run(data), settled.run(data)
        assert SUITE.equivalent(expected, result)
    assert result.readings > expected.readings
