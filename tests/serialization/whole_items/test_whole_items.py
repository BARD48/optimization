import random

import pytest

from velopt.serialization.whole_items import PackItem, pack_whole
from velopt.serialization.whole_items.baseline import join_and_cut
from velopt.serialization.whole_items.benchmark import SUITE


def in_bytes(text):
    return len(text.encode())


def make(pick, count):
    return [
        PackItem(
            f"n{number}",
            f"<{number}:" + pick.choice("xü語") * pick.choice((0, 3, 20, 90, 700)) + ">",
            pick.randint(0, 3),
        )
        for number in range(count)
    ]


@pytest.mark.parametrize("measure", [len, in_bytes])
@pytest.mark.parametrize("seed", range(6))
def test_the_limit_holds_and_nothing_is_broken_or_forgotten(seed, measure):
    pick = random.Random(seed)
    for _ in range(80):
        items = make(pick, pick.randint(0, 25))
        budget = pick.choice((0, 5, 30, 200, 1000, 5000))
        separator = pick.choice(("", "\n", "\n--\n"))
        mark = pick.choice((None, " [cut]"))
        options = {"separator": separator, "measure": measure, "cut_mark": mark}
        packed = pack_whole(items, budget, pointer_share=pick.choice((0, 0.25, 1)), **options)
        assert measure(packed.text) <= budget
        names = (*packed.whole, *packed.cut, *packed.pointed, *packed.unnamed)
        assert sorted(names) == sorted(item.name for item in items)
        places = {item.name: packed.text.find(item.text) for item in items}
        found = [places[name] for name in packed.whole]
        assert -1 not in found and found == sorted(found)
        for name in packed.pointed:
            assert f"[{name}: " in packed.text and places[name] == -1
        assert mark or not packed.cut


def test_what_fits_is_simply_joined_up_to_the_exact_limit():
    items = [PackItem("a", "aaaa" * 20), PackItem("b", "bb"), PackItem("c", "c" * 60)]
    text = "\n\n".join(item.text for item in items)
    packed = pack_whole(items, len(text))
    assert packed.text == text and packed.whole == ("a", "b", "c")
    less = pack_whole(items, len(text) - 1)
    assert less.whole == ("a", "b") and less.pointed == ("c",)
    assert less.text.endswith("bb\n\n[c: 60 characters, left out]")


def test_priority_chooses_and_the_given_order_stays():
    ranks = (1, 3, 0, 3, 2)
    items = [PackItem(name, name * 100, rank) for name, rank in zip("abcde", ranks, strict=True)]
    packed = pack_whole(items, 380, separator="\n")
    assert packed.whole == ("b", "d", "e")
    assert packed.pointed == ("a", "c")
    assert packed.text.split("\n") == [
        "[a: 100 characters, left out]",
        "b" * 100,
        "[c: 100 characters, left out]",
        "d" * 100,
        "e" * 100,
    ]


def test_equal_priorities_go_by_position_and_the_result_is_always_the_same():
    items = [PackItem(str(number), "x" * 100) for number in range(9)]
    first = pack_whole(items, 500)
    assert first.whole == ("0", "1", "2")
    assert all(pack_whole(iter(items), 500) == first for _ in range(3))


def test_an_item_that_does_not_fit_leaves_its_room_to_smaller_ones():
    items = [PackItem("big", "b" * 500, 9), PackItem("small", "s" * 100, 1)]
    packed = pack_whole(items, 200)
    assert packed.whole == ("small",) and packed.pointed == ("big",)


def test_an_oversized_item_is_cut_and_marked_only_on_request():
    items = [PackItem("intro", "i" * 40), PackItem("big", "0123456789" * 100, 5)]
    assert pack_whole(items, 200).cut == ()
    packed = pack_whole(items, 200, cut_mark=" [cut]")
    assert packed.cut == ("big",) and packed.pointed == ("intro",)
    assert len(packed.text) == 200
    kept = packed.text.split("\n\n")[1]
    assert kept.endswith(" [cut]") and items[1].text.startswith(kept.removesuffix(" [cut]"))
    # An item that would fit into an empty message is not cut, only pointed at.
    middling = [PackItem("a", "a" * 150, 2), PackItem("b", "b" * 150, 1)]
    assert pack_whole(middling, 200, cut_mark=" [cut]").pointed == ("b",)


def test_a_cut_in_bytes_never_splits_a_character():
    items = [PackItem("big", "語" * 100)]
    for budget in range(8, 40):
        packed = pack_whole(items, budget, measure=in_bytes, cut_mark="~")
        assert in_bytes(packed.text) == budget - (budget - 1) % 3
        assert set(packed.text) == {"語", "~"}


def test_pointers_that_do_not_fit_are_counted():
    items = [PackItem(f"item-{number:02}", "x" * 300, -number) for number in range(50)]
    packed = pack_whole(items, 400)
    assert packed.whole == ("item-00",)
    # 300 + 2 x 35 + 18 characters and three separators; a third pointer would be 427.
    assert packed.pointed == ("item-01", "item-02") and len(packed.text) == 394
    assert len(packed.unnamed) == 47 and packed.text.endswith("\n\n[47 more left out]")
    wide = pack_whole(items, 400, pointer_share=1)
    assert wide.whole == () and len(wide.pointed) > 5


def test_a_pointer_never_replaces_something_shorter():
    items = [PackItem("a", "x" * 200, 5), PackItem("b", "tiny"), PackItem("c", "")]
    packed = pack_whole(items, 60)
    assert packed.whole == ("b", "c") and packed.pointed == ("a",)


def test_own_words_for_what_is_left_out():
    items = [PackItem("a", "x" * 99), PackItem("b", "y" * 99), PackItem("c", "z" * 99)]
    packed = pack_whole(
        items, 14, separator=" ", pointer=lambda item: f"see {item.name}", more=lambda n: f"+{n}"
    )
    assert packed.text == "see a see b +1"


def test_very_small_budgets_and_no_items():
    items = [PackItem("a", "x" * 50), PackItem("b", "y" * 50)]
    nothing = pack_whole(items, 3)
    assert nothing.text == "" and nothing.unnamed == ("a", "b")
    empty = pack_whole([], 10)
    assert empty.text == "" and empty.whole == empty.unnamed == ()


@pytest.mark.parametrize(
    ("items", "options"),
    [
        ([], {"budget": -1}),
        ([], {"pointer_share": 1.5}),
        ([], {"cut_mark": ""}),
        ([PackItem("a", "x", float("nan"))], {}),
    ],
)
def test_wrong_arguments_are_refused(items, options):
    with pytest.raises(ValueError, match=r"budget|number"):
        pack_whole(items, **{"budget": 10, **options})


def test_the_suite_breaks_nothing_and_serves_the_urgent():
    messages = SUITE.datasets["small"]()
    usual, packed = (variant.run(messages) for variant in SUITE.variants)
    assert SUITE.equivalent(usual, packed)
    before, after = SUITE.observe(usual), SUITE.observe(packed)
    assert after["broken"] == 0 < before["broken"]
    assert after["not_mentioned"] < before["not_mentioned"]
    assert after["urgent_whole_pct"] > before["urgent_whole_pct"]
    items = messages[0]
    assert join_and_cut(items, 10**6).text == pack_whole(items, 10**6).text
