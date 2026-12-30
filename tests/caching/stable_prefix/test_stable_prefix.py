import itertools
import json
import os
import random
import subprocess
import sys

import pytest

from velopt.caching.stable_prefix import Part, baseline, common_prefix, encode_parts, order_parts
from velopt.caching.stable_prefix.benchmark import repeated, same_parts
from velopt.caching.stable_prefix.optimized import RATES


def names(parts):
    return "".join(part.name for part in parts)


def test_what_changes_least_goes_first_and_equal_rates_keep_their_order():
    parts = [
        Part("a", 1, "request"),
        Part("b", 1, "session"),
        Part("c", 1, "constant"),
        Part("d", 1, "request"),
        Part("e", 1, "constant"),
        Part("f", 1, "session"),
    ]
    assert names(order_parts(parts)) == "cebfad"
    assert names(order_parts(iter(parts))) == "cebfad"
    assert names(parts) == "abcdef"  # the caller's list is left alone


def test_every_order_of_the_same_parts_only_moves_them():
    parts = [Part(str(n), n, rate) for n, rate in enumerate((*RATES, "constant"))]
    for order in itertools.permutations(parts):
        result = order_parts(order)
        assert sorted(result, key=lambda p: p.name) == parts
        assert [RATES.index(p.changes) for p in result] == [0, 0, 1, 2]


def test_pinned_parts_are_never_moved_past_each_other():
    parts = [
        Part("q", 0, "request"),
        Part("1", 0, "session", pinned=True),
        Part("2", 0, "request", pinned=True),
        Part("3", 0, "constant", pinned=True),
        Part("c", 0, "constant"),
        Part("s", 0, "session"),
    ]
    assert names(order_parts(parts)) == "c1sq23"


def test_pinning_holds_for_random_parts():
    pick = random.Random(4)
    for _ in range(300):
        parts = [
            Part(str(n), n, pick.choice(RATES), pick.random() < 0.5)
            for n in range(pick.randrange(9))
        ]
        result = order_parts(parts)
        assert sorted(result, key=lambda p: p.content) == parts
        assert [p for p in result if p.pinned] == [p for p in parts if p.pinned]
        free = [p for p in result if not p.pinned]
        assert free == sorted(
            (p for p in parts if not p.pinned), key=lambda p: RATES.index(p.changes)
        )


def test_no_parts_and_one_part():
    assert order_parts([]) == [] and encode_parts([]) == b""
    assert encode_parts(order_parts([Part("a", None)])) == b'["a",null]\n'


def test_equal_content_gives_equal_bytes():
    first = Part("o", {"b": {"y": 1, "x": [2, 1]}, "a": {"p", "q", "r"}})
    second = Part("o", {"a": {"r", "q", "p"}, "b": {"x": [2, 1], "y": 1}})
    assert encode_parts([first]) == encode_parts([second])
    assert encode_parts([first]) != baseline.encode_parts([Part("o", {"b": 1, "a": 2})])
    assert json.loads(encode_parts([first])) == [
        "o",
        {"a": ["p", "q", "r"], "b": {"x": [2, 1], "y": 1}},
    ]


def test_the_bytes_do_not_depend_on_the_process():
    code = (
        "from velopt.caching.stable_prefix import Part, encode_parts;"
        "print(encode_parts([Part('s', {'kiwi', 'lime', 'plum', 'pear', frozenset({'a', 'b'})})]))"
    )
    seen = {
        subprocess.run(
            [sys.executable, "-c", code],
            env={**os.environ, "PYTHONHASHSEED": seed, "PYTHONPATH": os.pathsep.join(sys.path)},
            capture_output=True,
            text=True,
            check=True,
            timeout=60,
        ).stdout
        for seed in ("1", "2")
    }
    assert len(seen) == 1 and "kiwi" in seen.pop()


def test_line_breaks_and_other_letters_stay_inside_their_part():
    parts = [Part("ğ\n", 'line\nbreak "quoted" ş'), Part("b", "x")]
    encoded = encode_parts(parts)
    assert [json.loads(line) for line in encoded.split(b"\n")[:-1]] == [
        [part.name, part.content] for part in parts
    ]
    assert "ş".encode() in encoded


@pytest.mark.parametrize(
    ("content", "error"),
    [(object(), TypeError), (float("nan"), ValueError), ({1: 0, "1": 0}, TypeError)],
)
def test_content_without_one_clear_encoding_is_refused(content, error):
    with pytest.raises(error):
        encode_parts([Part("a", content)])


def test_an_unknown_rate_is_refused():
    with pytest.raises(ValueError, match="constant, session, request"):
        Part("a", 1, "sometimes")


@pytest.mark.parametrize("kind", [bytes, str])
def test_the_common_beginning_is_the_one_a_plain_loop_finds(kind):
    pick = random.Random(9)
    for length in [0, 1, 2, 3, 7, 4095, 4096, 4097, 8192, 9000, 20_000]:
        whole = "".join(pick.choices("ab", k=length))
        places = {0, 1, length // 2, length - 1, min(length, 4096)} if length else set()
        for place in places:
            if 0 <= place < length:
                other = f"{whole[:place]}x{whole[place + 1 :]}"
                pair = (whole, other) if kind is str else (whole.encode(), other.encode())
                assert common_prefix(*pair) == common_prefix(*pair[::-1]) == place
                assert baseline.common_prefix(*pair) == place
        same = whole if kind is str else whole.encode()
        assert common_prefix(same, same) == length
        assert common_prefix(same, same[: length // 3]) == length // 3


def test_text_is_not_compared_with_bytes():
    with pytest.raises(TypeError, match="text with text"):
        common_prefix("a", b"a")


def test_ordering_makes_more_of_a_series_repeat():
    def series(prepare):
        return [
            prepare(
                [
                    Part("time", number),
                    Part("rules", "r" * 500, "constant"),
                    Part("reader", "s" * 50, "session"),
                ]
            )
            for number in range(5)
        ]

    usual = series(lambda parts: baseline.encode_parts(baseline.order_parts(parts)))
    ordered = series(lambda parts: encode_parts(order_parts(parts)))
    assert same_parts(usual, ordered)
    assert repeated(usual)["repeated_share"] < 0.05 < 0.7 < repeated(ordered)["repeated_share"]
