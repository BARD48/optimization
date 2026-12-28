import json
import math
import random
import struct
import sys
from decimal import ROUND_HALF_EVEN, Decimal, localcontext

import pytest

from velopt.bench.data import vector_answer
from velopt.vectors.fused_pipeline import VectorError, baseline, optimized, vectors_to_text


def answer(*vectors, order=None):
    """An answer with the vectors' components given as JSON text."""
    places = order or range(len(vectors))
    items = ",".join(f'{{"index":{i},"vector":[{",".join(vectors[i])}]}}' for i in places)
    return f'{{"items":[{items}]}}'.encode()


def outcome(convert, data, **options):
    try:
        return convert(data, **options)
    except VectorError:
        return VectorError


def same(data, **options):
    expected = outcome(baseline.vectors_to_text, data, **options)
    assert outcome(vectors_to_text, data, **options) == expected
    return expected


@pytest.mark.parametrize("dims", [None, 1, 5, 16])
@pytest.mark.parametrize("normalize", [False, True])
@pytest.mark.parametrize("decimals", [1, 6, 12])
def test_the_text_equals_the_separate_steps(dims, normalize, decimals):
    data = vector_answer(9, 16, seed=decimals)
    texts = same(data, dims=dims, normalize=normalize, decimals=decimals)
    assert len(texts) == 9
    assert all(text.count(",") == (dims or 16) - 1 for text in texts)


def bit_patterns(pick, count):
    found = []
    while len(found) < count:
        (value,) = struct.unpack("<d", pick.randbytes(8))
        if math.isfinite(value):
            found.append(value)
    return found


def test_any_double_is_written_like_format_does():
    pick = random.Random(2)
    for _ in range(40):
        values = bit_patterns(pick, 20)
        for decimals in (1, 6, 12):
            data = json.dumps({"items": [{"index": 0, "vector": values}]}).encode()
            expected = "[" + ",".join(format(v, f".{decimals}f") for v in values) + "]"
            assert vectors_to_text(data, decimals=decimals) == [expected]
            assert vectors_to_text(data, decimals=decimals, dims=20) == [expected]


def test_rounding_is_half_to_even_on_the_exact_binary_value():
    values = [0.5, 1.5, 0.125, 0.375, 0.0625, 2.675, 1.005, 0.15, -0.125, 1e-7, 5e-7, 1.0000005]
    values += [pick / 2**20 for pick in range(1, 4000, 37)]
    data = json.dumps({"items": [{"index": 0, "vector": values}]}).encode()
    for decimals in (1, 2, 6, 12):
        with localcontext() as context:
            context.prec = 400
            step = Decimal(1).scaleb(-decimals)
            expected = [format(Decimal(v).quantize(step, ROUND_HALF_EVEN), "f") for v in values]
        assert vectors_to_text(data, decimals=decimals) == ["[" + ",".join(expected) + "]"]


def test_the_norm_is_the_plain_sum_from_left_to_right():
    pick = random.Random(6)
    differs = 0
    for _ in range(60):
        values = [pick.gauss(0, 1) * 10 ** pick.randint(-3, 3) for _ in range(200)]
        total = 0.0
        for value in values:
            total += value * value
        norm = math.sqrt(total)
        differs += total != math.fsum(value * value for value in values)
        data = json.dumps({"items": [{"index": 0, "vector": values}]}).encode()
        expected = "[" + ",".join(f"{value / norm:.12f}" for value in values) + "]"
        assert vectors_to_text(data, normalize=True, decimals=12) == [expected]
    assert differs, "the data does not tell the two sums apart"


def test_signs_and_integers():
    data = answer(["-0.0", "-0", "0", "-1e-9", "7", "-3", "1E2", "123456789012345678901"])
    text = "[-0.000000,0.000000,0.000000,-0.000000,7.000000,-3.000000,100.000000,"
    for dims in (None, 8):
        assert same(data, dims=dims) == [text + "123456789012345683968.000000]"]
    assert same(answer(["-0.0", "0.0"]), normalize=True) == ["[-0.000000,0.000000]"]
    assert same(answer(["-0.0", "-2"]), normalize=True) == ["[-0.000000,-1.000000]"]


def test_integers_too_long_for_a_double_are_rounded_like_floats():
    values = [2**53 + 1, 2**53 + 3, 2**70 + 2**17, 10**30 + 1, -(2**64) - 1]
    data = answer([str(value) for value in values])
    assert same(data) == ["[" + ",".join(f"{float(v):.6f}" for v in values) + "]"]
    same(data, normalize=True)


def test_a_vector_without_length_stays_as_it_is():
    assert same(answer(["0.0", "0"]), normalize=True) == ["[0.000000,0.000000]"]
    # 1e-200 squared is zero as a double, so the norm is zero too.
    assert same(answer(["1e-200", "1e-7"]), dims=1, normalize=True, decimals=1) == ["[0.0]"]


def test_squares_that_overflow_are_an_error_only_when_normalising():
    data = answer(["1e200", "1.0"])
    assert same(data, normalize=True) is VectorError
    assert same(data) == [f"[{1e200:.6f},1.000000]"]


@pytest.mark.parametrize("number", ["1e999", "-1e999", "1" + "0" * 400, "NaN", "-Infinity"])
def test_a_component_that_is_not_finite(number):
    for normalize in (False, True):
        assert same(answer(["1.0", number]), normalize=normalize) is VectorError
        assert same(answer(["1.0", number]), normalize=normalize, dims=2) is VectorError
    cut = same(answer(["1.0", number]), dims=1)
    assert cut == (VectorError if number in ("NaN", "-Infinity") else ["[1.000000]"])


def test_order_and_other_members():
    data = (
        b' {"items": "old", "x": [1e999, {"items": 3}], "items": [\n'
        b'{"vector": [2], "index": 9, "\\u0069ndex": 1, "note": [[]]},'
        b'{"vector": [1], "vector": [1.5], "index": 0}], "usage": null}\t'
    )
    assert same(data) == ["[1.500000]", "[2.000000]"]
    assert same(bytearray(data)) == ["[1.500000]", "[2.000000]"]
    shuffled = answer(*[[str(n)] for n in range(50)], order=random.Random(1).sample(range(50), 50))
    assert same(shuffled, decimals=1) == [f"[{n}.0]" for n in range(50)]


def test_no_items():
    assert same(b'{"items": []}') == []
    assert same(b'{"items": []}', dims=3, normalize=True) == []


@pytest.mark.parametrize(
    "document",
    [
        "", "[]", "3", "null", "{}", '{"items": null}', '{"items": {}}', '{"items": "[]"}',
        '{"items": [1]}', '{"items": [[0, [1]]]}', '{"items": ["index vector"]}',
        '{"items": [{"index": 0}]}', '{"items": [{"vector": [1]}]}',
        '{"items": [{"index": 0, "vector": null}]}', '{"items": [{"index": 0, "vector": []}]}',
        '{"items": [{"index": 0, "vector": "12"}]}', '{"items": [{"index": 0, "vector": {}}]}',
        '{"items": [{"index": 0, "vector": [1, "2"]}]}',
        '{"items": [{"index": 0, "vector": [1, "2.5"]}]}',
        '{"items": [{"index": 0, "vector": [1.5, null]}]}',
        '{"items": [{"index": 0, "vector": [1.5, true]}]}',
        '{"items": [{"index": 0, "vector": [1.5, [2.5]]}]}',
        '{"items": [{"index": 0, "vector": [1.5, NaN]}]}',
        '{"items": [{"index": 1, "vector": [1.5]}]}',
        '{"items": [{"index": -1, "vector": [1.5]}]}',
        '{"items": [{"index": 0.0, "vector": [1.5]}]}',
        '{"items": [{"index": "0", "vector": [1.5]}]}',
        '{"items": [{"index": false, "vector": [1.5]}]}',
        '{"items": [{"index": null, "vector": [1.5]}]}',
        '{"items": [{"index": 0, "vector": [1.5]}, {"index": 0, "vector": [1.5]}]}',
        '{"items": [{"index": 0, "vector": [1.5]}, {"index": 2, "vector": [1.5]}]}',
        '{"items": [{"index": 0, "vector": [1.5]}, {"index": 1, "vector": [1.5, 2.5]}]}',
        '{"items": [{"index": 0, "vector": [1.5, 2.5]}, {"index": 1, "vector": [1.5]}]}',
        '{"items": [{"index": 0, "vector": [1.5]}], "other": Infinity}',
        '\ufeff{"items": [{"index": 0, "vector": [1.5]}]}',
        '{"items": [{"index": 0, "vector": [01.5]}]}',
        '{"items": [{"index": 0, "vector": [1.5,]}]}',
    ],
)  # fmt: skip
@pytest.mark.parametrize("dims", [None, 1])
def test_every_irregularity_is_an_error(document, dims):
    assert same(document.encode(), dims=dims) is VectorError
    assert same(document.encode(), dims=dims, normalize=True) is VectorError


def test_dims_beyond_the_vectors():
    data = answer(["1.5", "2.5"])
    assert same(data, dims=2) == ["[1.500000,2.500000]"]
    assert same(data, dims=3) is VectorError


def test_components_cut_off_must_still_be_numbers():
    for bad in ('"3"', "null", "true", "[]", "1.", "01", "1e", "-", "NaN", "0x1"):
        assert same(answer(["1.5", bad]), dims=1) is VectorError


def test_damage_at_every_position():
    data = answer(["1.5", "-2e3"], ["0.25", "7"], order=[1, 0])
    for end in range(len(data)):
        assert same(data[:end]) is VectorError
        assert same(data[:end] + b"\xff" + data[end:]) is VectorError
    assert same(data + b"x") is VectorError
    assert same(data + b" \n") is not VectorError


def test_random_damage_is_judged_as_by_the_separate_steps():
    pick = random.Random(3)
    data = answer(["1.5", "-2e3", "0"], ["0.25", "7", "-0.0"], order=[1, 0])
    results = set()
    for _ in range(3000):
        damaged = bytearray(data)
        damaged[pick.randrange(len(data))] = pick.choice(b'0123456789.-+eE,[]{}":x ')
        results.add(
            same(bytes(damaged), dims=pick.choice((None, 2)), normalize=True) is VectorError
        )
    assert results == {True, False}


def test_integers_beyond_the_digit_limit_and_deep_nesting():
    limit = sys.get_int_max_str_digits()
    for number, fails in (("9" * limit, False), ("9" * (limit + 1), True)):
        assert (same(answer(["1.5", number]), dims=1) is VectorError) == fails
    deep = b'{"items": [], "x": ' + b"[" * 200_000 + b"]" * 200_000 + b"}"
    assert same(deep) is VectorError


@pytest.mark.parametrize(
    "options",
    [{"dims": 0}, {"dims": -1}, {"dims": True}, {"dims": 1.0}, {"decimals": 0}, {"decimals": 13},
     {"decimals": True}, {"decimals": 6.0}, {"decimals": None}],
)  # fmt: skip
def test_wrong_options_are_not_the_answers_fault(options):
    for convert in (vectors_to_text, baseline.vectors_to_text):
        with pytest.raises(ValueError) as caught:
            convert(b'{"items": []}', **options)
        assert not isinstance(caught.value, VectorError)


def test_data_must_be_bytes():
    for data in ('{"items": []}', None, 3):
        with pytest.raises(TypeError):
            vectors_to_text(data)


def test_cut_components_are_not_converted(monkeypatch):
    converted = []

    def counted(value):
        converted.append(value)
        return float(value)

    monkeypatch.setattr(optimized, "float", counted, raising=False)
    data = answer(["1.5", "2.5", "3.5", "4.5"], ["5.5", "6.5", "7.5", "8.5"])
    assert vectors_to_text(data, dims=1) == ["[1.500000]", "[5.500000]"]
    assert converted == [b"1.5", b"5.5"]


def test_templates_do_not_pile_up():
    for width in range(1, 60):
        vectors_to_text(answer(["1.5"] * width))
    assert optimized._template.cache_info().currsize <= 32
