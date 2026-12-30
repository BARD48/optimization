import random

import pytest

from velopt.reliability.unreferenced_sweep import (
    RecordsUnusable,
    StoredObject,
    sweep_unreferenced,
)
from velopt.reliability.unreferenced_sweep.benchmark import SUITE, MemoryStore

NOW, GRACE = 10_000.0, 100.0


def thing(name, age=1000.0, size=10):
    return StoredObject(name, size, NOW - age)


def sweep(store, records, *, is_named=None, **options):
    return sweep_unreferenced(
        store,
        lambda: list(records),
        is_named or records.__contains__,
        **{
            "prefix": "out/",
            "grace": GRACE,
            "clock": lambda: NOW,
            "dry_run": False,
            **options,
        },
    )


@pytest.mark.parametrize("seed", range(8))
def test_only_old_unnamed_objects_of_the_prefix_go(seed):
    pick = random.Random(seed)
    objects = [
        thing(f"{pick.choice(('out/', 'output/', 'other/'))}{n}", pick.choice((1, 50, 150, 900)))
        for n in range(300)
    ]
    records = {item.name for item in objects if pick.random() < 0.5} | {"out/kept", "out/missing"}
    store = MemoryStore([*objects, thing("out/kept")], page_size=pick.randint(1, 50))
    before = set(store.objects)
    garbage = {
        item.name
        for item in objects
        if item.name.startswith("out/")
        and item.name not in records
        and NOW - item.modified >= GRACE
    }
    report = sweep(store, records)
    assert set(report.deleted) == garbage and before - set(store.objects) == garbage
    assert report.listed == report.referenced + report.young + len(report.found)
    assert not report.spared and not report.failed and not report.more


def test_a_dry_run_is_the_default_and_touches_nothing():
    store = MemoryStore([thing("out/a", size=7), thing("out/b", size=5), thing("out/c")])
    report = sweep_unreferenced(
        store,
        lambda: ["out/c"],
        lambda name: pytest.fail("a dry run needs no second look"),
        prefix="out/",
        grace=GRACE,
        clock=lambda: NOW,
    )
    assert report.dry_run and report.found_bytes == 12 and report.deleted == []
    assert [found.name for found in report.found] == ["out/a", "out/b"]
    assert len(store.objects) == 3


def test_the_grace_period_ends_exactly_when_it_says():
    store = MemoryStore(
        [thing("out/exact", GRACE), thing("out/younger", GRACE - 0.001), thing("out/future", -50)]
    )
    report = sweep(store, {"out/other"})
    assert report.deleted == ["out/exact"] and report.young == 2


def broken():
    yield "out/a"
    raise ConnectionError("the database went away")


@pytest.mark.parametrize(
    ("names", "reason"),
    [
        (list, "no record names anything"),
        (lambda: ["a", "output/a"], "no record names anything"),  # spelled in another way
        (broken, "cannot be read: the database"),  # half a list is no list
        (lambda: None, "cannot be read"),
    ],
)
def test_records_that_cannot_be_right_remove_nothing(names, reason):
    store = MemoryStore([thing("out/a"), thing("out/b")])
    with pytest.raises(RecordsUnusable, match=reason):
        sweep_unreferenced(store, names, lambda name: False, prefix="out/", grace=1, dry_run=False)
    assert len(store.objects) == 2 and store.requests == 0


def test_the_second_look_spares_what_has_changed_since():
    store = MemoryStore([thing(f"out/{name}") for name in "abcd"])
    records = {"out/z"}

    def is_named(name):
        if name == "out/a":  # while the sweep deals with the first one, the others change
            records.add("out/b")
            store.objects["out/c"] = StoredObject("out/c", 10, NOW)
            del store.objects["out/d"]
        return name in records

    report = sweep(store, records, is_named=is_named)
    assert report.deleted == ["out/a"]
    assert report.spared == ["out/b", "out/c", "out/d"]
    assert set(store.objects) == {"out/b", "out/c"}


def test_an_error_with_one_object_does_not_stop_the_others():
    class Store(MemoryStore):
        def delete(self, name):
            if name == "out/b":
                raise PermissionError("locked")
            super().delete(name)

    def is_named(name):
        if name == "out/c":
            raise TimeoutError("no answer")
        return False

    store = Store([thing(f"out/{name}") for name in "abcd"])
    report = sweep(store, {"out/z"}, is_named=is_named)
    assert report.deleted == ["out/a", "out/d"]
    assert report.failed == {
        "out/b": "PermissionError: locked",
        "out/c": "TimeoutError: no answer",
    }
    assert set(store.objects) == {"out/b", "out/c"}


def test_an_error_while_listing_deletes_nothing():
    class Store(MemoryStore):
        def page(self, prefix, token):
            if token is not None:
                raise ConnectionError("page 2")
            return super().page(prefix, token)

    store = Store([thing(f"out/{number}") for number in range(20)], page_size=5)
    with pytest.raises(ConnectionError, match="page 2"):
        sweep(store, {"out/z"})
    assert len(store.objects) == 20


def test_one_run_is_bounded_and_later_ones_do_the_rest():
    store = MemoryStore([thing(f"out/{number:03}") for number in range(25)], page_size=4)
    store.objects["out/999"] = thing("out/999")
    sizes = []
    while True:
        report = sweep(store, {"out/999"}, limit=10)
        sizes.append((len(report.deleted), report.more))
        if not report.more:
            break
    assert sizes == [(10, True), (10, True), (5, False)]
    assert set(store.objects) == {"out/999"}


def test_a_store_that_lists_too_much_does_not_lose_foreign_objects():
    class Store(MemoryStore):
        def page(self, prefix, token):
            return super().page("", token)

    store = Store([thing("out/a"), thing("mine/b")])
    assert sweep(store, {"out/z"}).listed == 1
    assert set(store.objects) == {"mine/b"}


@pytest.mark.parametrize(
    "wrong",
    [{"prefix": ""}, {"prefix": "out"}, {"prefix": "/"}, {"grace": 0}, {"limit": 0}],
)
def test_wrong_arguments_are_refused(wrong):
    with pytest.raises(ValueError, match="must be"):
        sweep(MemoryStore([]), {"out/a"}, **wrong)


def test_only_the_careful_sweep_loses_nothing():
    world = SUITE.datasets["small"]()
    usual, careful = (variant.run(world) for variant in SUITE.variants)
    assert usual.lost > 0 and careful.lost == 0
    assert SUITE.equivalent(usual, careful)
