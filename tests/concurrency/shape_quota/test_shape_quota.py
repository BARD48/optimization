import random
import threading

import pytest

from velopt.concurrency.shape_quota import ShapeQuota, baseline, shape_of


def test_variable_parts_are_replaced():
    uuid = "123e4567-e89b-12d3-a456-426614174000"
    assert shape_of("HTTPS://Example.ORG/a/2030/07/x9.html#top") == (
        "https://example.org/a/{n}/{n}/x{n}.html"
    )
    assert shape_of(f"/item/{uuid}") == shape_of("/item/0123456789abcdef") == ":///item/{id}"
    assert shape_of("/l?b=2&a=1&a=3") == shape_of("/l?a=9&b=")
    assert shape_of("/decade") == ":///decade"


def test_one_shape_does_not_starve_others():
    quota = ShapeQuota(3)
    allowed = [quota.admit(f"/day/{n}").allowed for n in range(10)]
    assert allowed == [True] * 3 + [False] * 7
    assert quota.admit("/about").allowed
    assert quota.admit("/day/99").reason == "shape quota"
    assert quota.admitted == 4


def test_large_real_collections_pass_with_generous_limits_like_the_baseline():
    pick = random.Random(1)
    addresses = [f"/shop/{pick.choice('abc')}/{pick.randrange(10**6)}" for _ in range(500)]
    quota, usual = ShapeQuota(10_000, total=400), baseline.TotalBudget(400)
    for address in addresses:
        assert quota.admit(address).allowed == usual.admit(address).allowed
    assert quota.admit("/x").reason == usual.admit("/x").reason == "budget"


def test_depth_and_repeated_segments():
    quota = ShapeQuota(10, max_depth=3, max_repeats=2)
    assert quota.admit("/a/b/c").allowed
    assert quota.admit("/a/b/c/d").reason == "depth"
    assert quota.admit("/a/a/b").allowed
    assert quota.admit("/a/a/a").reason == "repeated segment"
    assert quota.admitted == 2


def test_a_full_table_leaves_one_common_allowance_for_new_shapes():
    quota = ShapeQuota(2, max_shapes=2)
    for address in ("/a", "/b"):
        assert quota.admit(address).allowed
    assert [quota.admit(x).allowed for x in ("/c", "/d", "/e", "/f")] == [True, True, False, False]
    assert quota.shapes == 2
    assert quota.admit("/a").allowed


def test_odd_addresses_and_custom_shapes():
    quota = ShapeQuota(1, shape=lambda address: address[:1])
    assert quota.admit("").allowed
    assert quota.admit("http://[bad").allowed
    assert not quota.admit("hello").allowed
    assert shape_of("http://[bad/1") == "http://[bad/{n}"
    assert ShapeQuota(1).admit("http://[bad/1").allowed


@pytest.mark.parametrize(
    "options",
    [{"per_shape": 0}, {"total": 0}, {"max_depth": 0}, {"max_repeats": 0}, {"max_shapes": 0}],
)
def test_wrong_limits(options):
    with pytest.raises(ValueError):
        ShapeQuota(**{"per_shape": 1, **options})
    with pytest.raises(ValueError):
        baseline.TotalBudget(0)


def test_concurrent_callers_respect_the_limits():
    quota = ShapeQuota(100, total=150)
    results = []

    def ask(kind):
        results.extend(quota.admit(f"/{kind}/{n}").allowed for n in range(200))

    threads = [threading.Thread(target=ask, args=(k,)) for k in ("x", "y", "x", "y")]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(5)
    assert sum(results) == 150 == quota.admitted
