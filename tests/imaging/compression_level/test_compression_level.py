import random
import zlib

import pytest

from velopt.bench.data import raw_image
from velopt.imaging.compression_level import Trial, choose_level, pick_level, sample_rows
from velopt.imaging.compression_level.benchmark import SUITE, rows_of, same_pixels
from velopt.imaging.direct_png import encode_png

TRIALS = [Trial(1, 5_000, 0.001), Trial(6, 3_000, 0.002), Trial(9, 2_900, 0.050)]


class Clock:
    """Each compression takes the next given number of seconds."""

    def __init__(self, seconds):
        self.now, self.calls, self.seconds = 0.0, 0, iter(seconds)

    def __call__(self):
        if self.calls % 2:
            self.now += next(self.seconds)
        self.calls += 1
        return self.now


@pytest.mark.parametrize(
    ("worth", "level"), [(100, 9), (1_000_000, 6), (100_000_000, 1), (2_000, 9), (2_100, 6)]
)
def test_a_step_up_is_taken_only_if_a_second_saves_enough(worth, level):
    # From 1 to 6: 2,000,000 bytes a second. From 6 to 9: about 2,083 bytes a second.
    assert pick_level(TRIALS, worth=worth) == level


def test_the_order_of_the_trials_does_not_matter_and_equals_go_to_the_lower_level():
    for _ in range(5):
        shuffled = random.Random(4).sample(TRIALS, len(TRIALS))
        assert pick_level(shuffled) == pick_level(TRIALS)
    assert pick_level([Trial(9, 10, 1.0), Trial(2, 10, 1.0)]) == 2
    assert pick_level(iter([Trial(4, 1, 1.0)])) == 4


def test_a_more_expensive_second_never_raises_the_level():
    draw = random.Random(8)
    for _ in range(200):
        trials = [Trial(n, draw.randrange(1, 9999), draw.random()) for n in range(1, 10)]
        by_time = {trial.level: trial.seconds for trial in trials}
        chosen = [pick_level(trials, worth=worth) for worth in (1, 100, 10_000, 1e6, 1e9)]
        times = [by_time[level] for level in chosen]
        assert times == sorted(times, reverse=True)


def test_an_injected_clock_makes_the_choice_deterministic():
    text = b"the same words again and again " * 400
    slow_nine = [0.001, 0.001, 0.002, 0.002, 0.003, 0.003, 9.0, 9.0]
    assert {choose_level(text, timer=Clock(slow_nine)) for _ in range(5)} == {
        choose_level(text, timer=Clock(slow_nine))
    }
    assert choose_level(text, timer=Clock([5, 5, 0, 0]), levels=(1, 9)) == 9
    assert choose_level(text, timer=Clock([0, 0, 5, 5]), levels=(1, 9)) == 1


def test_the_fastest_repeat_counts():
    noise = random.Random(1).randbytes(5_000)  # no level can shrink it: only time decides
    clock = Clock([1.0, 3.0, 9.0, 0.5])
    assert choose_level(noise, levels=(1, 9), repeats=2, timer=clock) == 9
    assert clock.calls == 8


def test_the_sample_is_bounded_and_made_of_whole_rows():
    rows = [bytes([y % 256]) * 10 for y in range(1000)]
    padded = b"".join(row + b"\xee\xee" for row in rows)
    sample = sample_rows(padded, 10, 1000, stride=12, bands=3, rows=2)
    assert sample == b"".join(rows[y] for y in (0, 1, 499, 500, 998, 999))
    assert sample_rows(padded[:-2], 10, 1000, stride=12, bands=1, rows=2) == rows[499] + rows[500]
    assert len(sample_rows(padded * 9, 10, 9000, stride=12)) == 4 * 8 * 10


@pytest.mark.parametrize("height", [1, 5, 32, 33])
def test_a_small_image_is_sampled_once_and_whole(height):
    pixels = random.Random(height).randbytes(height * 7)
    sample = sample_rows(pixels, 7, height)
    assert len(sample) == min(height, 32) * 7
    if height <= 32:
        assert sample == pixels


def test_whatever_is_chosen_the_pixels_are_the_same():
    page = raw_image("photo", 60, 50)
    level = choose_level(sample_rows(page.pixels, page.stride, page.height))
    assert 1 <= level <= 9
    expected = rows_of(encode_png(page.pixels, 60, 50, level=9))
    assert rows_of(encode_png(page.pixels, 60, 50, level=level)) == expected
    data = SUITE.datasets["small"]()
    nine, chosen = (variant.run(data) for variant in SUITE.variants[:2])
    assert same_pixels(nine, chosen) and not same_pixels(nine, nine[::-1])


@pytest.mark.parametrize("levels", [(), (0,), (10,), (1, -1)])
def test_levels_outside_1_to_9_are_refused(levels):
    with pytest.raises(ValueError, match="levels"):
        choose_level(b"x", levels=levels)


def test_wrong_arguments_are_refused():
    with pytest.raises(ValueError, match="empty"):
        choose_level(b"")
    with pytest.raises(ValueError, match="repeats"):
        choose_level(b"x", repeats=0)
    with pytest.raises(ValueError, match="trial"):
        pick_level([])
    with pytest.raises(ValueError, match="worth"):
        pick_level(TRIALS, worth=0)
    for wrong in ({"row_bytes": 0}, {"height": 0}, {"stride": 3}, {"bands": 0}, {"rows": 0}):
        with pytest.raises(ValueError, match="at least 1"):
            sample_rows(b"x" * 40, **{"row_bytes": 4, "height": 10, **wrong})
    with pytest.raises(ValueError, match="too few"):
        sample_rows(b"x" * 39, 4, 10)


def test_other_buffers_are_accepted():
    data = zlib.compress(b"abc" * 100)
    assert sample_rows(bytearray(data), 1, len(data), bands=1, rows=999) == data
    assert 1 <= choose_level(memoryview(data)) <= 9
