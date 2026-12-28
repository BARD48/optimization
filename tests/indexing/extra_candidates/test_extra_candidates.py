import random
from fractions import Fraction

import pytest

from velopt.indexing.extra_candidates import baseline, benchmark, fused_search, lost_words


def by_hand(lists, constant=60):
    """The fusion with exact numbers; equal scores by first appearance."""
    scores, order = {}, []
    for found in lists:
        seen = []
        for candidate in found:
            if candidate not in seen:
                seen.append(candidate)
                scores[candidate] = scores.get(candidate, 0) + Fraction(1, constant + len(seen))
            if candidate not in order:
                order.append(candidate)
    return sorted(order, key=lambda candidate: (-scores[candidate], order.index(candidate)))


def source(result, log=None):
    def ask(text):
        if log is not None:
            log.append(text)
        return iter(result)

    return ask


def near(left, right, lists, constant=60):
    """Same order, except that sums of floats may order exact ties the other way round."""
    exact = {}
    for found in lists:
        for rank, candidate in enumerate(dict.fromkeys(found), 1):
            exact[candidate] = exact.get(candidate, 0) + Fraction(1, constant + rank)
    return [exact[candidate] for candidate in left] == [exact[candidate] for candidate in right]


def test_nothing_certain_is_displaced_and_the_order_is_that_of_the_fusion():
    pick = random.Random(1)
    for _ in range(80):
        lists = [pick.sample(range(25), pick.randrange(15)) for _ in range(pick.randrange(4))]
        more = pick.sample(range(40), pick.randrange(30))
        keep = pick.randrange(8)
        limit = keep + pick.randrange(12)
        first = fused_search("a", [source(one) for one in lists], keep=keep, limit=limit)
        assert not first.extra_used and first.lost == ()
        assert near(first.candidates, by_hand(lists)[:limit], lists)
        found = fused_search(
            "a",
            [source(one) for one in lists],
            other="b",
            extra=source(more),
            keep=keep,
            limit=limit,
        )
        assert found.extra_used and found.lost == ("b",)
        assert set(first.candidates[:keep]) <= set(found.candidates)
        assert set(more[: min(keep, limit - keep)]) <= set(found.candidates)
        everything = {candidate for one in [*lists, more] for candidate in one}
        assert len(found.candidates) == len(set(found.candidates)) == min(limit, len(everything))
        full = fused_search(
            "a", [source(one) for one in lists], other="b", extra=source(more), keep=0, limit=99
        ).candidates
        assert near(full, by_hand([*lists, more]), [*lists, more])
        assert found.candidates == [c for c in full if c in set(found.candidates)]


@pytest.mark.parametrize(
    ("other", "asked"),
    [
        ("replace filter", False),
        ("Filter, REPLACE filter!", False),
        ("please replace the filter", False),
        ("", False),
        (None, False),
        ("replace the filter of the X200", True),
        ("replace filter 7", True),
        ("Filterung", True),
    ],
)
def test_the_extra_source_is_asked_only_for_lost_content(other, asked):
    main, more = [], []
    found = fused_search(
        "replace filter",
        [source([1, 2], main), source([2], main)],
        other=other,
        extra=source([3], more),
        ignore={"please", "the", "of"},
    )
    assert main == ["replace filter"] * 2
    assert more == ([other] if asked else [])
    assert found.extra_used is asked and (3 in found.candidates) is asked


def test_what_is_found_again_does_not_push_out_what_is_new():
    known = list(range(20))
    found = fused_search(
        "a",
        [source(known), source(known[::-1])],
        other="a b",
        extra=source(["new", *known]),
        keep=5,
        limit=10,
    )
    assert "new" in found.candidates and len(found.candidates) == 10
    assert "new" not in by_hand([known, known[::-1], ["new", *known]])[:10]


def test_without_an_extra_source_the_loss_is_only_reported():
    found = fused_search("a", [source([1])], other="a b")
    assert (found.candidates, found.extra_used, found.lost) == ([1], False, ("b",))


def test_lost_words_are_listed_once_in_order():
    assert lost_words("Straße nach Rom, nach ROM und Ulm", "STRASSE", ignore={"und"}) == (
        "nach",
        "rom",
        "ulm",
    )
    assert lost_words("", "a") == () and lost_words("a", "") == ("a",)


def test_ties_follow_the_order_of_the_sources():
    lists = [["a", "b"], ["b", "a"], ["c"], ["d"]]
    for _ in range(3):
        found = fused_search("q", [source(one) for one in lists])
        assert found.candidates == ["a", "b", "c", "d"]


def test_a_repeat_within_a_list_counts_once():
    found = fused_search("q", [source(["a", "b", "b", "b", "c"]), source(["c"])])
    assert found.candidates == ["c", "a", "b"]
    assert by_hand([["a", "b", "b", "b", "c"], ["c"]]) == ["c", "a", "b"]


def test_empty_lists_and_no_sources():
    assert fused_search("q", []).candidates == []
    assert fused_search("q", [source([])], other="w", extra=source([])).candidates == []
    assert fused_search("q", [], other="w", extra=source([5])).candidates == [5]
    assert fused_search("q", [source([1])], keep=0, limit=0).candidates == []


@pytest.mark.parametrize("options", [{"keep": 5, "limit": 4}, {"keep": -1}, {"constant": -1}])
def test_impossible_settings_are_refused(options):
    with pytest.raises(ValueError, match=r"keep|constant"):
        fused_search("q", [], **options)


def test_errors_of_a_source_are_passed_on():
    def broken(text):
        raise OSError(text)

    with pytest.raises(OSError, match="other"):
        fused_search("q", [source([1])], other="other", extra=broken)


def test_the_wanted_documents_are_found_with_half_of_the_scans():
    collection = benchmark.make(200, 8)
    twice, once = (variant.run(collection) for variant in benchmark.SUITE.variants)
    assert twice.found == once.found == [True] * 8 and all(once.kept) and all(twice.kept)
    assert once.scans * 2 == twice.scans and once.scored < twice.scored
    assert not all(
        request.wanted
        in fused_search(request.short, [benchmark.Engine(collection).lookup]).candidates
        for request in collection.requests
    )
    assert baseline.ranked([[1, 2], [2]], 1) == [2]
