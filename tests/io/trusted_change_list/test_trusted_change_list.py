import json
import random
from datetime import UTC, date, datetime, timedelta, timezone

import pytest

from velopt.io.trusted_change_list import ChangeListTrust
from velopt.io.trusted_change_list.benchmark import SUITE, make_world

HOUR, DAY = 3600.0, 86_400.0
VISIT = datetime(2024, 5, 10, 12, 0, tzinfo=UTC).timestamp()
OLD, NEW = "2024-05-01T10:00:00Z", "2024-05-11T10:00:00Z"
NOW = VISIT + 2 * DAY


def trusted(sample=5, **options):
    """A trust that has learned to believe the source ``s``."""
    trust = ChangeListTrust(min_sample=sample, min_changes=1, **options)
    trust.learn("s", NEW, VISIT, changed=True)
    for _ in range(sample - 1):
        trust.learn("s", OLD, VISIT, changed=False)
    assert trust.trusts("s")
    return trust


def test_nothing_is_believed_before_the_sample_is_complete():
    trust = ChangeListTrust(min_sample=5, min_changes=2)
    outcomes = [(NEW, True), (OLD, False), (OLD, False), (NEW, True), (OLD, False)]
    for stated, changed in outcomes:
        assert not trust.trusts("s") and trust.must_fetch("s", OLD, VISIT, NOW)
        trust.learn("s", stated, VISIT, changed)
    assert trust.trusts("s") and not trust.must_fetch("s", OLD, VISIT, NOW)
    assert trust.must_fetch("s", NEW, VISIT, NOW)


def test_dates_that_never_moved_with_a_change_prove_nothing():
    trust = ChangeListTrust(min_sample=5, min_changes=1)
    for _ in range(1000):
        trust.learn("s", OLD, VISIT, changed=False)
    assert not trust.trusts("s")


def test_the_first_contradiction_takes_the_trust_away():
    trust = trusted()
    trust.learn("s", OLD, VISIT, changed=True)
    assert not trust.trusts("s") and trust.must_fetch("s", OLD, VISIT, NOW)
    for _ in range(4):
        trust.learn("s", OLD, VISIT, changed=False)
    assert not trust.trusts("s")  # it starts from zero
    trust.learn("s", NEW, VISIT, changed=True)
    assert trust.trusts("s")


def test_an_announced_change_that_did_not_happen_is_no_evidence():
    trust = ChangeListTrust(min_sample=1, min_changes=1)
    for _ in range(10):
        trust.learn("s", NEW, VISIT, changed=False)
    assert trust.state() == {"s": [0, 0]}
    trust = trusted()
    trust.learn("s", NEW, VISIT, changed=False)
    assert trust.trusts("s")


def test_sources_are_judged_apart():
    trust = trusted()
    assert trust.must_fetch("other", OLD, VISIT, NOW)
    trust.learn("other", OLD, VISIT, changed=True)
    assert trust.trusts("s")
    trust.forget("s")
    trust.forget("never seen")
    assert not trust.trusts("s")


@pytest.mark.parametrize(
    ("stated", "announced"),
    [
        ("2024-05-10T11:50:00Z", False),
        ("2024-05-10T13:50:00+02:00", False),
        ("2024-05-10T11:58:00Z", None),  # within the tolerance of five minutes
        ("2024-05-10T12:04:00Z", None),
        ("2024-05-10T12:06:00Z", True),
        ("2024-05-10", None),  # the day of the visit
        (date(2024, 5, 10), None),
        ("2024-05-10T00:00:00Z", None),  # a day in the form of a moment
        ("2024-05-09", None),  # may still last at noon, far enough in the west
        ("2024-05-08", False),
        (date(2024, 5, 8), False),
        ("2024-05-11", None),  # may have begun at noon, far enough in the east
        ("2024-05-12", True),
        ("2024-05-10T06:00:00", None),  # without a zone
        ("2024-05-09T20:00:00", False),
        (datetime(2024, 5, 10, 11, 0, tzinfo=timezone(timedelta(hours=-3))), True),
        (" 2024-05-01 ", False),
        ("2024-05", None),
        ("yesterday", None),
        ("", None),
        (None, None),
    ],
)
def test_what_a_date_says_about_a_visit_at_noon(stated, announced):
    trust = trusted()
    assert trust.must_fetch("s", stated, VISIT, NOW) is (announced is not False)
    before = trust.state()
    trust.learn("s", stated, VISIT, changed=True)
    if announced is None:
        assert trust.state() == before  # no answer, so no evidence either way
    else:
        assert trust.trusts("s") is announced


def test_every_item_is_visited_from_time_to_time():
    trust = trusted(recheck_after=30 * DAY)
    assert not trust.must_fetch("s", OLD, VISIT, VISIT + 30 * DAY - 1)
    assert trust.must_fetch("s", OLD, VISIT, VISIT + 30 * DAY)


def test_an_item_without_a_visit_is_fetched_and_teaches_nothing():
    trust = trusted()
    before = trust.state()
    assert trust.must_fetch("s", OLD, None, NOW)
    trust.learn("s", OLD, None, changed=True)
    assert trust.state() == before


def test_the_state_survives_a_restart():
    trust = trusted()
    saved = json.loads(json.dumps(trust.state()))
    again = ChangeListTrust(min_sample=5, min_changes=1, state=saved)
    assert again.trusts("s") and again.state() == trust.state()
    for broken in ({"s": 1}, {"s": [1]}, {"s": ["x", 1]}):
        with pytest.raises(ValueError, match="saved state"):
            ChangeListTrust(state=broken)


@pytest.mark.parametrize(
    "options",
    [
        {"min_sample": 0},
        {"min_changes": 0},
        {"min_sample": 2, "min_changes": 3},
        {"recheck_after": 0},
        {"tolerance": -1},
        {"tolerance": float("nan")},
    ],
)
def test_wrong_arguments_are_refused(options):
    with pytest.raises(ValueError):
        ChangeListTrust(**options)


@pytest.mark.parametrize("seed", range(4))
def test_a_source_that_begins_to_lie_is_caught_within_the_recheck(seed):
    """Dates are right for a while and then stay put. No change is missed for longer than agreed."""
    pick = random.Random(seed)
    recheck = 5 * DAY
    trust = ChangeListTrust(min_sample=10, min_changes=2, recheck_after=recheck)
    honest_until = VISIT + 20 * DAY
    changed_at = dict.fromkeys(range(12), VISIT - 50 * DAY)
    stated = dict(changed_at)
    seen: dict[int, tuple[float, float]] = {}
    skipped, longest_wait = 0, 0.0
    now = VISIT
    for _ in range(300):
        now += 6 * HOUR
        for item in changed_at:
            if pick.random() < 0.03:
                changed_at[item] = now - pick.uniform(600, 5 * HOUR)
                if now < honest_until:
                    stated[item] = changed_at[item]
        for item, moment in changed_at.items():
            text = datetime.fromtimestamp(stated[item], UTC).isoformat()
            last_fetch, version = seen.get(item, (None, None))
            if trust.must_fetch("s", text, last_fetch, now):
                trust.learn("s", text, last_fetch, changed=version != moment)
                seen[item] = (now, moment)
            else:
                skipped += 1
                if version != moment:
                    assert now >= honest_until
                    longest_wait = max(longest_wait, now - moment)
    assert skipped > 100
    assert longest_wait <= recheck
    assert not trust.trusts("s")


def test_the_benchmark_finds_the_same_changes_with_fewer_visits():
    usual, trusting = (variant.run(make_world(20, 30)) for variant in SUITE.variants)
    assert trusting.changed == usual.changed
    assert usual.fetches == 4 * 20 * 30 and trusting.fetches < usual.fetches
