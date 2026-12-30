import json
import random
from datetime import date, timedelta

import pytest

from velopt.reliability.stated_coverage import (
    Figure,
    Period,
    Source,
    Unavailable,
    benchmark,
    combine,
    common_period,
    from_record,
    measure,
    render,
    to_record,
)

DAY = date(2030, 1, 1)


def day(number):
    return DAY + timedelta(days=number)


def period(start, end):
    return Period(day(start), day(end))


def source(name, since=0, value=1, reason=None, error=None, **options):
    def read(asked):
        if error:
            raise error
        return value

    return Source(name, read, lambda: day(since), unusable=lambda: reason, **options)


def test_the_first_source_that_covers_the_period_is_used():
    found = measure([source("short", 5), source("long", 0, 7)], period(2, 9))
    assert (found.value, found.source, found.fallback, found.complete) == (7, "long", True, True)
    assert not found.same_definition
    assert found.passed_over == (("short", "holds only 2030-01-06 to 2030-01-09"),)
    first = measure([source("short", 2), source("long")], period(2, 9))
    assert (first.source, first.fallback, first.same_definition) == ("short", False, True)


def test_no_source_covers_it_so_refuse_or_cut_as_chosen():
    sources = [source("a", 8, 1), source("b", 4, 2), source("c", 4, 3)]
    refused = measure(sources, period(0, 10))
    assert isinstance(refused, Unavailable) and len(refused.reasons) == 3
    assert not hasattr(refused, "value")
    cut = measure(sources, period(0, 10), short="cut")
    assert (cut.source, cut.covered, cut.complete) == ("b", period(4, 10), False)
    nothing = measure(sources, period(-5, 2), short="cut")
    assert nothing.reasons[0] == ("a", "holds nothing of the period")


def test_an_unusable_or_failing_source_is_named_and_never_becomes_zero():
    sources = [
        source("off", reason="switched off"),
        source("broken", error=ConnectionError("secret address")),
        source("blank", value=None),
    ]
    found = measure(sources, period(0, 2), short="cut")
    assert found == Unavailable(
        period(0, 2),
        (
            ("off", "switched off"),
            ("broken", "failed while being read (ConnectionError)"),
            ("blank", "returned nothing"),
        ),
    )
    zero = measure([*sources, source("spare", value=0)], period(0, 2))
    assert (zero.value, len(zero.passed_over)) == (0, 3)


def test_a_cut_source_that_fails_leads_to_the_next_best():
    sources = [source("most", 1, error=TimeoutError()), source("less", 3, 5)]
    found = measure(sources, period(0, 9), short="cut")
    assert (found.value, found.covered) == (5, period(3, 9))
    assert found.passed_over == (("most", "failed while being read (TimeoutError)"),)


def test_a_window_that_moves_during_the_read_is_noticed():
    oldest = [day(0)]

    def read(asked):
        oldest[0] = day(3)
        return 1

    moving = Source("moving", read, lambda: oldest[0])
    found = measure([moving], period(0, 9))
    assert found.reasons == (("moving", "dropped a part of the period while being read"),)


def test_a_source_that_lags_does_not_cover_the_newest_days():
    lagging = source("lag", until=lambda: day(5))
    assert isinstance(measure([lagging], period(0, 9)), Unavailable)
    assert measure([lagging], period(0, 9), short="cut").covered == period(0, 5)
    assert measure([lagging], period(0, 5)).complete


def test_random_sources_agree_with_a_plain_model():
    pick = random.Random(5)
    for _ in range(2000):
        kinds = [pick.choice(["fine", "off", "fails"]) for _ in range(pick.randint(1, 4))]
        starts = [pick.randrange(12) for _ in kinds]
        sources = [
            source(
                f"s{n}",
                start,
                n,
                reason="off" if kind == "off" else None,
                error=OSError() if kind == "fails" else None,
            )
            for n, (kind, start) in enumerate(zip(kinds, starts, strict=True))
        ]
        first = pick.randrange(8)
        asked = period(first, first + pick.randint(1, 6))
        short = pick.choice(["refuse", "cut"])
        found = measure(sources, asked, short=short)
        fine = [(n, s) for n, (k, s) in enumerate(zip(kinds, starts, strict=True)) if k == "fine"]
        whole = [n for n, s in fine if day(s) <= asked.start]
        part = sorted((s, n) for n, s in fine if day(s) < asked.end)
        if whole:
            assert (found.value, found.covered) == (whole[0], asked)
        elif short == "cut" and part:
            assert (found.value, found.covered.start) == (part[0][1], day(part[0][0]))
            assert found.covered.end == asked.end
        else:
            assert isinstance(found, Unavailable)


def test_combining_keeps_the_weakest():
    asked = period(0, 10)
    whole = measure([source("a", value=2)], asked)
    spare = measure([source("x", reason="off"), source("b", value=3)], asked)
    both = combine([whole, spare], sum)
    assert (both.value, both.source, both.fallback, both.same_definition) == (
        5,
        "a + b",
        True,
        False,
    )
    cut = measure([source("c", 4, 5)], asked, short="cut")
    mixed = combine([whole, cut], sum)
    assert isinstance(mixed, Unavailable)
    assert mixed.reasons[0] == ("combination", "the parts cover different periods")
    common = common_period([whole, cut])
    assert common == period(4, 10)
    again = [measure([source("a", value=1)], common), measure([source("c", 4)], common)]
    assert combine(again, sum).value == 2
    gone = measure([source("d", reason="off")], asked)
    assert combine([whole, gone, gone], sum) == Unavailable(asked, (("d", "off"),))
    assert common_period([whole, gone]) is None and common_period([]) is None
    with pytest.raises(ValueError, match="different periods"):
        combine([whole, measure([source("a")], period(0, 1))], sum)
    with pytest.raises(ValueError, match="nothing"):
        combine([], sum)


def test_the_line_shows_the_period_that_is_true():
    asked = period(0, 10)
    cut = measure([source("x", reason="off"), source("b", 4, 1500)], asked, short="cut")
    assert render(cut, "Sales", lambda v: f"{v:,}") == (
        "Sales, 2030-01-05 to 2030-01-10 only (asked for 2030-01-01 to 2030-01-10): 1,500 "
        "[from b, which counts differently]"
    )
    one = measure([source("x", reason="off"), source("b", same_definition=True)], period(0, 1))
    assert render(one, "Sales") == "Sales, 2030-01-01: 1 [from b]"
    none = measure([source("x", reason="off")], period(0, 1))
    assert render(none, "Sales") == "Sales, 2030-01-01: unavailable, because x: off"


def test_a_cache_keeps_every_field():
    asked = period(0, 10)
    cut = measure([source("a", reason="off"), source("b", 4)], asked, short="cut")
    gone = measure([source("a", reason="off")], asked)
    for answer in (cut, gone):
        assert from_record(json.loads(json.dumps(to_record(answer)))) == answer
    assert isinstance(cut, Figure)
    for missing in to_record(cut):
        record = to_record(cut)
        del record[missing]
        with pytest.raises(KeyError):
            from_record(record)


def test_wrong_arguments():
    with pytest.raises(ValueError, match="start before"):
        period(3, 3)
    with pytest.raises(ValueError, match="source"):
        measure([], period(0, 1))
    with pytest.raises(ValueError, match="source"):
        measure([source("a"), source("a")], period(0, 1))
    with pytest.raises(ValueError, match="short"):
        measure([source("a")], period(0, 1), short="zero")


def test_the_benchmark_shows_what_the_baseline_hides():
    data = benchmark.SUITE.datasets["medium"]()
    plain, stated = (variant.run(data) for variant in benchmark.SUITE.variants)
    assert benchmark.agree_where_whole(plain, stated)
    facts = [benchmark.SUITE.observe(shown)["wrong_without_saying"] for shown in (plain, stated)]
    assert facts[0] > 0 and facts[1] == 0
