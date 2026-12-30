import random

import pytest

from velopt.indexing.repeated_block_filter import baseline, benchmark, page_furniture


def pages_with(line, on, total):
    return [
        f"body {'x' * n}\n{line if n < on else 'other ' + 'x' * n}\nend {'y' * n}"
        for n in range(total)
    ]


def lines_of(found):
    return [line for line, _ in found.furniture]


def test_a_line_on_most_pages_is_left_out_and_the_rest_stays():
    pages = [f"Header\ntext number {'x' * n}\nFooter" for n in range(6)]
    found = page_furniture(pages)
    assert found.furniture == (("Header", 6), ("Footer", 6))
    assert found.texts() == [f"text number {'x' * n}\n" for n in range(6)]
    assert found.originals == tuple(pages)
    assert found.removed == ((0, 2),) * 6


@pytest.mark.parametrize(("on", "out"), [(5, False), (6, True), (10, True)])
def test_the_share_is_a_border_that_counts_as_reached(on, out):
    found = page_furniture(pages_with("menu", on, 10), share=0.6)
    assert ("menu" in lines_of(found)) is out


def test_the_share_does_not_suffer_from_rounding():
    """0.55 * 100 is a little more than 55 in binary."""
    assert "menu" in lines_of(page_furniture(pages_with("menu", 55, 100), share=0.55))


@pytest.mark.parametrize(("total", "out"), [(1, False), (3, False), (4, True)])
def test_a_short_source_loses_nothing(total, out):
    found = page_furniture([f"same\nbody {'x' * n}" for n in range(total)], min_pages=4)
    assert bool(found.furniture) is out


def test_a_line_repeated_within_one_page_counts_once():
    pages = ["again\n" * 50 + "a", "b", "c", "d", "e"]
    assert page_furniture(pages).furniture == ()
    everywhere = [f"again\nagain\nbody {'x' * n}" for n in range(5)]
    found = page_furniture(everywhere)
    assert found.furniture == (("again", 5),)
    assert found.text(2) == "body xx"  # both of them go


def test_running_numbers_are_recognised_at_the_ends_of_a_page():
    pages = [f"Chapter {n}\nbody {'x' * n}\nPage {n + 9} of 120" for n in range(5)]
    found = page_furniture(pages)
    assert found.furniture == (("Chapter 0", 5), ("Page 9 of 120", 5))
    assert found.text(3) == "body xxx\n"
    assert page_furniture(pages, number_lines=0).furniture == ()


def test_rows_of_numbers_inside_a_page_are_not_furniture():
    pages = [
        "\n".join(["top", "head", *(f"{n * r} {n + r}" for r in range(9)), "x", "y"])
        for n in range(1, 9)
    ]
    found = page_furniture(pages)
    assert lines_of(found) == ["top", "head", "x", "y"]
    assert all(len(found.text(page).splitlines()) == 9 for page in range(8))


def test_a_number_is_not_the_sign_that_replaces_it():
    pages = [f"{'zero 0' if n % 2 else 'zero ' + str(n + 5)}\nbody {'x' * n}" for n in range(6)]
    assert lines_of(page_furniture(pages)) == ["zero 5"]
    inside = [f"a{'x' * n}\nb{'x' * n}\nitem 0\nc{'x' * n}\nd{'x' * n}" for n in range(3)]
    ends = [f"item {n}\nq{'x' * n}" for n in range(3)]
    assert page_furniture([*inside, *ends], share=0.6, number_lines=1).furniture == ()


def test_no_page_is_left_empty():
    pages = [*(f"Header\nbody {'x' * n}\nFooter" for n in range(8)), "Header\n\nFooter"]
    found = page_furniture(pages)
    assert found.text(8) == pages[8] and found.removed[8] == ()
    same = page_furniture(["only this"] * 9)
    assert same.texts() == ["only this"] * 9 and same.furniture == ()


def test_blank_pages_are_not_counted():
    pages = ["", " \n\t\n", *(f"Header\nbody {'x' * n}" for n in range(4)), *[""] * 20]
    found = page_furniture(pages)
    assert found.furniture == (("Header", 4),)
    assert found.texts()[:2] == ["", " \n\t\n"]
    assert page_furniture([]).texts() == [] and page_furniture([""]).texts() == [""]


def test_only_spacing_may_differ():
    pages = [f"{' ' * n}Our   menu\t\nbody {'x' * n}" for n in range(5)]
    assert page_furniture(pages).furniture == (("Our   menu", 5),)
    cases = [f"{'MENU' if n % 2 else 'menu'}\nbody {'x' * n}" for n in range(6)]
    assert page_furniture(cases).furniture == ()


@pytest.mark.parametrize("end", ["\n", "\r\n", "\r", "\u2028"])
def test_line_ends_and_odd_characters_survive(end):
    pages = [end.join(["Kopf", f"Straße\ud800 {'x' * n}", "", "Fuß"]) for n in range(5)]
    found = page_furniture(pages)
    assert found.text(1) == f"Straße\ud800 x{end}{end}"


def test_kept_and_removed_lines_make_the_original():
    pick = random.Random(7)
    vocabulary = ["a", "b", "c 1", "c 2", "", " ", "d"]
    for _ in range(200):
        pages = ["\n".join(pick.choices(vocabulary, k=pick.randint(0, 7))) for _ in range(9)]
        found = page_furniture(pages, share=pick.choice([0.3, 0.6, 1.0]), min_pages=2)
        for number, page in enumerate(pages):
            lines = page.splitlines(keepends=True)
            gone = set(found.removed[number])
            kept = "".join(line for at, line in enumerate(lines) if at not in gone)
            assert found.text(number) == kept
            assert bool(kept.strip()) == bool(page.strip())
            assert all(lines[at].strip() for at in gone)


def test_searches_for_the_text_itself_find_the_same_in_fewer_lines():
    case = benchmark.make(2, 12)
    everything, filtered = (variant.run(case) for variant in benchmark.SUITE.variants)
    assert everything.answers == filtered.answers and any(everything.answers)
    assert filtered.lines == everything.lines - 2 * 12 * (len(benchmark.MENU) + 3)
    assert baseline.keep_everything(["a", "b"]).texts() == ["a", "b"]


@pytest.mark.parametrize(
    "options", [{"share": 0}, {"share": 1.1}, {"min_pages": 1}, {"number_lines": -1}]
)
def test_impossible_settings_are_refused(options):
    with pytest.raises(ValueError, match=next(iter(options))):
        page_furniture(["a"], **options)


def test_a_line_can_be_kept_on_one_page():
    pages = [f"Guide\nbody {'x' * n}\nPage {n}" for n in range(1, 7)]
    assert all("Guide" not in text for text in page_furniture(pages).texts())
    first = page_furniture(pages, keep_once=True)
    assert first.text(0) == pages[0] and first.removed[1:] == ((0, 2),) * 5
    assert first.furniture == page_furniture(pages).furniture
    chosen = page_furniture(pages, keep_once=True, keep_on=4)
    assert chosen.text(4) == pages[4] and chosen.removed[0] == (0, 2)
    assert sum("Guide" in text for text in chosen.texts()) == 1


def test_a_chosen_page_without_the_line_leaves_it_to_the_first_that_has_it():
    pages = [
        "Cover",
        *(f"Guide\nbody {'x' * n}" for n in range(5)),
        "Guide\nIndex\n" + "z",
    ]
    found = page_furniture(pages, keep_once=True, keep_on=0)
    assert [number for number, text in enumerate(found.texts()) if "Guide" in text] == [1]


def test_each_removed_line_stands_somewhere_after_random_pages():
    pick = random.Random(8)
    vocabulary = ["a", "b", "c 1", "c 2", "", "d", "e", "f"]
    for _ in range(300):
        pages = ["\n".join(pick.choices(vocabulary, k=pick.randint(0, 6))) for _ in range(8)]
        keep_on = pick.choice([None, pick.randrange(8)])
        plain = page_furniture(pages, share=0.4, min_pages=2)
        once = page_furniture(pages, share=0.4, min_pages=2, keep_once=True, keep_on=keep_on)
        assert once == page_furniture(
            pages, share=0.4, min_pages=2, keep_once=True, keep_on=keep_on
        )
        kept = {line for text in once.texts() for line in text.splitlines()}
        for line, _ in once.furniture:
            digits = line.rstrip("0123456789")
            assert line in kept or any(other.startswith(digits) for other in kept)
        for one, other in zip(once.removed, plain.removed, strict=True):
            assert set(one) <= set(other)


@pytest.mark.parametrize(
    "options",
    [{"keep_on": 0}, {"keep_once": True, "keep_on": 1}, {"keep_once": True, "keep_on": -1}],
)
def test_a_page_to_keep_on_must_exist_and_be_asked_for(options):
    with pytest.raises(ValueError, match="keep_on"):
        page_furniture(["a"], **options)
