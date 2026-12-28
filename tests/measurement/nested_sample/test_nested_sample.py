import bisect
import itertools
import math
import random

import pytest

from velopt.measurement.nested_sample import NestedSampler, in_sample
from velopt.measurement.nested_sample.benchmark import SUITE

IDS = [f"item-{number}" for number in range(8_000)]


def spread(share, count):
    """Six standard deviations: more than chance gives in a lifetime of tests."""
    return 6 * math.sqrt(share * (1 - share) * count)


def test_a_larger_sample_contains_every_smaller_one():
    pick = random.Random(1)
    shares = sorted(pick.random() for _ in range(12))
    samples = [set(NestedSampler(share).pick(IDS[:5000])) for share in [0, *shares, 1]]
    for smaller, larger in itertools.pairwise(samples):
        assert smaller <= larger
    assert len({len(sample) for sample in samples}) == len(samples)


@pytest.mark.parametrize("make", [str, int, lambda n: b"key-%d" % n, lambda n: f"ü{n * 1000:09}"])
@pytest.mark.parametrize("share", [0.001, 0.05, 0.5, 0.93])
def test_the_share_is_met_as_well_as_by_chance(make, share):
    kept = sum(1 for _ in NestedSampler(share).pick(make(number) for number in range(8_000)))
    assert abs(kept - share * 8_000) <= spread(share, 8_000)


def test_the_ids_are_spread_evenly_over_the_whole_range():
    """Chi-square over 50 equal parts; the bound is far out for 49 degrees of freedom."""
    upper = [NestedSampler((part + 1) / 50) for part in range(50)]
    counts = [0] * 50
    for identity in IDS:
        # From the part that holds the id on, every sample has it.
        counts[bisect.bisect_left(upper, True, key=lambda part, i=identity: part.keeps(i))] += 1
    expected = len(IDS) / 50
    assert sum((count - expected) ** 2 / expected for count in counts) < 110


def test_nothing_and_everything_are_exact():
    assert list(NestedSampler(0).pick(IDS)) == []
    assert list(NestedSampler(1).pick(IDS)) == IDS
    assert not any(in_sample(identity, 0.0) for identity in ("", b"", 0))
    assert all(in_sample(identity, 1.0) for identity in ("", b"", 0))


def test_another_salt_gives_an_independent_sample():
    first = set(NestedSampler(0.2, salt="a").pick(IDS))
    second = set(NestedSampler(0.2, salt="b").pick(IDS))
    assert abs(len(first & second) - 0.04 * len(IDS)) <= spread(0.04, len(IDS))


def test_salt_and_id_cannot_be_mixed_up():
    pairs = [("ab", "c"), ("a", "bc"), ("", "abc"), ("1:a", "bc"), ("a", "sbc")]
    votes = {tuple(in_sample(b + str(n), 0.5, salt=a) for n in range(64)) for a, b in pairs}
    assert len(votes) == len(pairs)


def test_ids_of_different_types_are_different_ids():
    forms = (lambda n: n, str, lambda n: str(n).encode(), lambda n: f"i{n}")
    votes = {tuple(in_sample(form(n), 0.5) for n in range(100)) for form in forms}
    assert len(votes) == len(forms)


def test_the_answers_are_the_same_everywhere():
    """Written down once; a change here would silently change everybody's samples."""
    ids = ["order-1", "order-2", "", "ğı-ş", "\ud800", b"\x00\xff", 0, -5, 2**80]
    assert [in_sample(identity, 0.5) for identity in ids] == [
        True,
        False,
        True,
        False,
        False,
        False,
        False,
        False,
        False,
    ]
    assert [n for n in range(200) if in_sample(n, 0.05, salt="s")] == [
        2,
        15,
        21,
        40,
        66,
        75,
        90,
        99,
        108,
        119,
        120,
        128,
        140,
        166,
    ]


def test_order_repetition_and_other_calls_do_not_matter():
    sampler = NestedSampler(0.3, salt="x")
    expected = [sampler.keeps(identity) for identity in IDS[:500]]
    assert [sampler.keeps(identity) for identity in reversed(IDS[:500])] == expected[::-1]
    assert [in_sample(identity, 0.3, salt="x") for identity in IDS[:500]] == expected
    twice = [IDS[0], IDS[0], IDS[1], IDS[1]]
    assert len(list(NestedSampler(0.999999).pick(twice))) in (0, 2, 4)


@pytest.mark.parametrize("identity", [True, 1.5, None, ("a",), bytearray(b"a")])
def test_ids_without_a_stable_form_are_refused(identity):
    with pytest.raises(TypeError, match="an id is"):
        in_sample(identity, 0.5)


@pytest.mark.parametrize("share", [-0.1, 1.1, 5, float("nan")])
def test_a_wrong_share_is_refused(share):
    with pytest.raises(ValueError, match="share"):
        NestedSampler(share)


def test_only_digests_give_nested_and_stable_samples():
    ids = SUITE.datasets["small"]()
    usual, stable = (SUITE.observe(variant.run(ids)) for variant in SUITE.variants)
    assert set(stable.values()) == {100.0}
    assert max(usual.values()) < 60
