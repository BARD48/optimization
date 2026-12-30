import random

import pytest

from velopt.bench.data import text
from velopt.measurement.reanchored_labels import (
    Label,
    compare_scores,
    content_digest,
    reanchor,
    score_answers,
)
from velopt.measurement.reanchored_labels.baseline import count_hits
from velopt.measurement.reanchored_labels.benchmark import SUITE, make

PASSAGE = " ".join(f"w{n}" for n in range(40))


def label(passage=PASSAGE, *, digest=True, case="q", old="1"):
    return Label(case, old, passage, content_digest(passage) if digest else None)


def one(passage, items, **options):
    return reanchor([label(passage)], items, **options)[0]


def test_an_unchanged_item_is_found_by_its_digest():
    anchor = one(PASSAGE, {"x": "other words here and there", "y": "  " + PASSAGE + "\n"})
    assert (anchor.how, anchor.ids, anchor.share) == ("digest", ("y",), 1.0)
    assert anchor.label.old_id == "1"


def test_a_passage_inside_a_larger_item_is_found_literally():
    anchor = one(PASSAGE, {"x": "Head. " + PASSAGE.replace(" ", "\n  ") + " tail"})
    assert (anchor.how, anchor.ids, anchor.share) == ("passage", ("x",), 1.0)


@pytest.mark.parametrize("several", ["all", "ambiguous"])
def test_a_passage_cut_in_two_is_found_in_both_parts(several):
    words = PASSAGE.split()
    items = {"b": " ".join(words[20:]), "a": " ".join(words[:20]), "c": "not at all in here"}
    anchor = one(PASSAGE, items, words=6, several=several)
    assert (anchor.how, anchor.ids, anchor.share) == ("passage", ("a", "b"), 0.8)


def test_a_part_that_holds_too_little_is_not_named():
    words = PASSAGE.split()
    items = {"a": " ".join(words[:7]), "b": " ".join(words[7:])}
    assert one(PASSAGE, items, words=6).ids == ("b",)
    assert one(PASSAGE, items, words=6, least_share=0.2).ids == ("a", "b")


@pytest.mark.parametrize(
    "copies", [{"x": PASSAGE, "y": PASSAGE}, {"x": f"a {PASSAGE}", "y": f"b {PASSAGE}"}]
)
def test_copies_give_all_or_are_ambiguous(copies):
    assert one(PASSAGE, copies).ids == ("x", "y")
    anchor = one(PASSAGE, copies, several="ambiguous")
    assert (anchor.how, anchor.ids, anchor.resolved) == ("ambiguous", ("x", "y"), False)


def test_nothing_is_guessed_from_similar_words():
    shuffled = PASSAGE.split()
    random.Random(1).shuffle(shuffled)
    anchor = one(PASSAGE, {"x": " ".join(shuffled), "y": PASSAGE.upper()})
    assert (anchor.how, anchor.ids) == ("unresolved", ())
    assert anchor.reason


def test_words_are_matched_whole():
    assert one("cat sat on the mat", {"x": "bobcat sat on the matting"}).how == "unresolved"


def test_a_short_passage_is_not_searched_for_but_its_digest_counts():
    assert one("yes and no", {"x": "well yes and no"}).reason == "the passage is too short"
    assert one("yes and no", {"x": "yes and no"}).how == "digest"
    assert one("yes, no and maybe", {"x": "so yes, no and maybe"}).how == "passage"


def test_no_items_leaves_everything_unresolved():
    assert [a.how for a in reanchor([label(), label(old="2", digest=False)], {})] == [
        "unresolved"
    ] * 2


def plain_reference(passage, items, windows, size, least_share):
    words = passage.split()
    size = min(size, len(words))
    room = len(words) - size
    starts = (
        sorted({i * room // (windows - 1) for i in range(windows)}) if windows > 1 else [room // 2]
    )
    found = []
    for identifier, content in items.items():
        whole = f" {' '.join(content.split())} "
        held = sum(f" {' '.join(words[s : s + size])} " in whole for s in starts)
        if held / len(starts) >= least_share - 1e-9:
            found.append(identifier)
    return tuple(sorted(found))


def test_the_index_finds_what_a_search_through_all_items_finds():
    draw = random.Random(8)
    for _ in range(1500):
        vocabulary = "ab" if draw.random() < 0.5 else "abcdef"
        items = {str(n): " ".join(draw.choices(vocabulary, k=draw.randrange(30))) for n in range(6)}
        passage = " ".join(draw.choices(vocabulary, k=draw.randint(4, 14)))
        windows, size = draw.randint(1, 6), draw.randint(3, 6)
        share = draw.choice((0.2, 0.4, 0.5, 1.0))
        anchor = reanchor(
            [label(passage, digest=False)], items, windows=windows, words=size, least_share=share
        )[0]
        assert anchor.ids == plain_reference(passage, items, windows, size, share)
        again = dict(sorted(items.items(), reverse=True))
        assert (
            anchor
            == reanchor(
                [label(passage, digest=False)],
                again,
                windows=windows,
                words=size,
                least_share=share,
            )[0]
        )


def scored(answers, *, lost=0, count=10):
    labels = [label(text(20, seed=n), case=str(n), old=str(n)) for n in range(count)]
    items = {f"i{n}": labels[n].passage for n in range(lost, count)}
    return score_answers(reanchor(labels, items), {str(n): [f"i{n}"] for n in answers})


def test_unresolved_labels_are_never_passed_and_stay_visible():
    score = scored(range(10), lost=2)
    assert (len(score.hit), len(score.missed), len(score.unresolved)) == (8, 0, 2)
    assert score.recall == 0.8 and score.unresolved_share == 0.2
    assert ("0", "0") in score.unresolved


def test_the_comparison():
    assert compare_scores(scored(range(5)), scored(range(8))).verdict == "better"
    worse = compare_scores(scored(range(8)), scored(range(5)))
    assert worse.verdict == "worse" and worse.difference == pytest.approx(-0.3)
    assert compare_scores(scored(range(8)), scored(range(9)), margin=0.2).verdict == "same"


def test_too_many_unresolved_labels_leave_it_undecided():
    low, high = scored(range(3), lost=2), scored(range(10), lost=2)
    assert compare_scores(low, high).verdict == "undecided"
    assert compare_scores(low, high, most_unresolved=0.2).verdict == "better"
    nothing = scored(range(10), lost=10)
    assert compare_scores(nothing, nothing, most_unresolved=1).verdict == "undecided"


def test_only_the_same_labels_are_compared():
    with pytest.raises(ValueError):
        compare_scores(scored(range(3)), scored(range(3), count=9))
    anchors = reanchor([label(), label()], {})
    with pytest.raises(ValueError):
        score_answers(anchors, {})


@pytest.mark.parametrize(
    "options",
    [{"windows": 0}, {"words": 2}, {"min_words": 2}, {"least_share": 0}, {"several": "first"}],
)
def test_wrong_numbers(options):
    with pytest.raises(ValueError):
        reanchor([label()], {}, **options)


def test_after_a_new_import_the_answers_are_seen_again():
    data = make(400)
    expected = [(one.case, one.old_id) for one in data.labels]
    assert count_hits(expected, data.answers) == 0
    old, new = SUITE.variants
    result = new.run(data)
    assert SUITE.equivalent(old.run(data), result)
    anchors = reanchor(data.labels, data.items)
    score = score_answers(anchors, data.answers)
    assert result.hits == len(score.hit) > 0.5 * len(data.labels)
    # Whatever was resolved is right, and only replaced items are unresolved.
    for anchor in anchors:
        number = anchor.label.old_id
        assert set(anchor.ids) <= {f"n{number}", f"n{number}a", f"n{number}b"}
        if not anchor.resolved:
            assert anchor.label.passage not in data.items.get(f"n{number}", "")


def test_without_a_change_both_ways_agree():
    data = make(200, same_ids=True)
    old, new = SUITE.variants
    assert old.run(data) == new.run(data)
