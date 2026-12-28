import itertools
import json
import random
import sys

import pytest

from velopt.bench.data import vectors
from velopt.vectors.batch_parse import baseline, optimized, parse_vector_batch


def outcome(parse, texts, **options):
    try:
        return parse(texts, **options)
    except ValueError:
        return ValueError


def test_the_values_are_those_of_json():
    pick = random.Random(1)
    batch = vectors(20, 7)
    batch[3] = [1, -2, 0, 10**20, 2**53 + 1, 5, -0]
    batch[4] = [1e308, 5e-324, -0.0, 1e-7, 1.0, 2.5, -1.7976931348623157e308]
    texts = [json.dumps(vector, indent=pick.choice((None, 2))) for vector in batch]
    texts[5] = f" \n{texts[5]}\t\r\n"
    expected = [list(map(float, json.loads(text))) for text in texts]
    for given in (texts, [text.encode() for text in texts], iter(texts)):
        result = parse_vector_batch(given)
        assert repr(result) == repr(expected)


FRAGMENTS = [
    "[1]", "[1", "1]", "[1],[2]", "[1,2]", "", " ", "1", "[]", "[[1]]", "]", "[", ",", "2],[3]",
    '["]"]', '["', '"]', "[1]]", "[[1]", "[null]", "[1,]", "[1] ,", "[1]\n[2]", "1],[2",
]  # fmt: skip


@pytest.mark.parametrize("size", [1, 2, 3])
def test_broken_texts_cannot_complete_each_other(size):
    fragments = FRAGMENTS if size < 3 else FRAGMENTS[:16]
    valid = 0
    for texts in itertools.product(fragments, repeat=size):
        expected = outcome(baseline.parse_vector_batch, texts)
        assert outcome(parse_vector_batch, texts) == expected
        valid += expected is not ValueError
    assert valid


def test_fragments_whose_number_would_agree():
    # Joined, these are valid JSON with as many vectors as there are texts.
    for texts in (["[1", "2],[3]"], ["[1],[2", "3]"], ["[1],[2]", "[3", "4]"]):
        assert len(json.loads(f"[{','.join(texts)}]")) == len(texts)
        with pytest.raises(ValueError, match="vector 0"):
            parse_vector_batch(texts)


@pytest.mark.parametrize(
    "bad",
    ["[NaN, 1]", "[Infinity, 1]", "[1, -Infinity]", "[1e999, 1]", "[1, 1" + "0" * 400 + "]",
     "[true, 1]", '["1", 1]', "[null, 1]", "[[1], 1]", "[1, 2", "{}", "null", "[1, 2, 3]",
     "[]", "[01, 1]"],
)  # fmt: skip
def test_the_message_names_the_vector(bad):
    for parse in (parse_vector_batch, baseline.parse_vector_batch):
        with pytest.raises(ValueError, match="vector 2: "):
            parse(["[1, 2]", "[3.5, 4]", bad, "[5, 6]"])


def test_bytes_that_are_not_utf_8():
    with pytest.raises(ValueError, match="vector 1: "):
        parse_vector_batch(["[1]", b"[1\xff]"])


def test_count_and_dims():
    texts = ["[1, 2]", "[3, 4]"]
    assert parse_vector_batch(texts, count=2, dims=2) == [[1.0, 2.0], [3.0, 4.0]]
    for count in (0, 1, 3):
        with pytest.raises(ValueError, match=f"expected {count} vectors, got 2"):
            parse_vector_batch(texts, count=count)
    with pytest.raises(ValueError, match="vector 0: 2 components, expected 3"):
        parse_vector_batch(texts, dims=3)
    with pytest.raises(ValueError, match="vector 1: 1 components, expected 2"):
        parse_vector_batch(["[1, 2]", "[3]"])


def test_nothing_and_empty_vectors():
    assert parse_vector_batch([]) == parse_vector_batch([], count=0, dims=5) == []
    assert parse_vector_batch(["[]", " [ ] "]) == [[], []]


def test_deep_nesting_and_long_integers():
    deep = "[" * 200_000 + "]" * 200_000
    long = "[" + "9" * (sys.get_int_max_str_digits() + 1) + "]"
    for bad in (deep, long):
        with pytest.raises(ValueError, match="vector 1: "):
            parse_vector_batch(["[1]", bad])


def test_a_sound_batch_is_decoded_once(monkeypatch):
    calls = []

    class Counted(json.JSONDecoder):
        def decode(self, text):
            calls.append(text)
            return super().decode(text)

    monkeypatch.setattr(optimized, "_DECODER", Counted())
    parse_vector_batch(["[1]"] * 50)
    assert len(calls) == 1
