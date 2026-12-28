import json
import math
import random
import struct
import threading

import pytest

from velopt.bench.data import vector_answer
from velopt.native.fused_vectors import VectorError, baseline, optimized, vectors_to_text
from velopt.vectors.fused_pipeline import optimized as reference


@pytest.fixture(params=["extension", "python"], autouse=True)
def route(request, monkeypatch):
    if request.param == "python":
        monkeypatch.setattr(optimized, "_native", None)
    elif optimized._native is None:
        pytest.skip("the compiled extension velopt._native is not installed")
    return request.param


def answer(*vectors, **more):
    """An answer whose components are JSON literals, given as text."""
    items = ",".join(
        f'{{"index":{index},"vector":[{",".join(vector)}]}}' for index, vector in enumerate(vectors)
    )
    rest = "".join(f",{json.dumps(name)}:{value}" for name, value in more.items())
    return f'{{"items":[{items}]{rest}}}'.encode()


def outcome(function, data, options):
    try:
        return function(data, **options)
    except ValueError as error:
        return type(error).__name__


def same(data, **options):
    return outcome(vectors_to_text, data, options) == outcome(
        reference.vectors_to_text, data, options
    )


@pytest.mark.parametrize("normalize", [False, True])
@pytest.mark.parametrize("dims", [None, 1, 7, 64])
def test_all_ways_give_the_same_text(dims, normalize):
    data = vector_answer(9, 64, seed=3)
    options = {"dims": dims, "normalize": normalize, "decimals": 7}
    texts = vectors_to_text(data, **options)
    assert texts == baseline.vectors_to_text(data, **options)
    assert texts == reference.vectors_to_text(data, **options)
    assert vectors_to_text(bytearray(data), **options) == texts


def finite_doubles(count, seed):
    pick = random.Random(seed)
    while count:
        (value,) = struct.unpack("<d", pick.randbytes(8))
        if math.isfinite(value):
            yield value
            count -= 1


@pytest.mark.parametrize("decimals", range(1, 13))
def test_random_bit_patterns_are_written_as_python_writes_them(decimals):
    values = list(finite_doubles(300, seed=decimals))
    values += [random.Random(decimals).uniform(-9, 9) for _ in range(300)]
    expected = "[" + ",".join(f"{value:.{decimals}f}" for value in values) + "]"
    assert vectors_to_text(answer(map(repr, values)), decimals=decimals) == [expected]


def test_exact_halves_go_to_the_even_neighbour():
    pick = random.Random(5)
    for decimals in range(1, 13):
        # An odd number of halves of the last digit is an exact tie in binary as well.
        ties = [(2 * pick.randrange(10**6) + 1) / 2 ** (decimals + 1) for _ in range(200)]
        values = [0.125, 0.375, -0.125, -0.375, 2.5e-7, 1.5e-6, *ties, *(-tie for tie in ties)]
        expected = "[" + ",".join(f"{value:.{decimals}f}" for value in values) + "]"
        assert vectors_to_text(answer(map(repr, values)), decimals=decimals) == [expected]


LITERALS = [
    "0", "-0", "-0.0", "0.0", "-0e5", "1", "-17", "1E5", "1e+2", "12.50e-1", "0.1", "5e-324",
    "2.4703282292062328e-324", "2.4703282292062327e-324", "1e-999", "-1e-999", "9007199254740993",
    "9007199254740995", "123456789012345678901234567890", "0.30000000000000004",
    "1.7976931348623157e308", "1" * 300, "0." + "3" * 900, "8.5e-7", "-4.9999999e-7",
]  # fmt: skip


@pytest.mark.parametrize("literal", LITERALS)
def test_every_way_to_write_a_number(literal):
    value = float(json.loads(literal))
    assert vectors_to_text(answer([literal])) == [f"[{value:.6f}]"]
    if abs(value) < 1e150:
        assert same(answer([literal, "0.25"]), normalize=True, decimals=12)


def test_lengths_of_zero_and_beyond_the_largest_float():
    assert vectors_to_text(answer(["0", "-0.0", "1e-200"]), normalize=True) == [
        "[0.000000,-0.000000,0.000000]"
    ]
    assert len(vectors_to_text(answer(["1e200"]))) == 1
    assert len(vectors_to_text(answer(["1e200", "1"]))) == 1
    with pytest.raises(VectorError):
        vectors_to_text(answer(["1e200"]), normalize=True)


def test_components_that_are_cut_off_must_be_numbers_of_any_size():
    assert vectors_to_text(answer(["1", "1e999"]), dims=1) == ["[1.000000]"]
    assert vectors_to_text(answer(["1", "9" * 700]), dims=1) == ["[1.000000]"]
    for wrong in ("null", "true", '"1"', "[]", "NaN", "1."):
        with pytest.raises(VectorError):
            vectors_to_text(answer(["1", wrong]), dims=1)


IRREGULAR = [
    "", "[]", "null", "{}", '{"items":{}}', '{"items":null}', '{"items":[1]}', '{"items":[[]]}',
    '{"items":[{}]}', '{"items":[{"index":0}]}', '{"items":[{"vector":[1]}]}',
    '{"items":[{"index":0,"vector":[]}]}', '{"items":[{"index":0,"vector":{}}]}',
    '{"items":[{"index":1,"vector":[1]}]}', '{"items":[{"index":-1,"vector":[1]}]}',
    '{"items":[{"index":0.0,"vector":[1]}]}', '{"items":[{"index":false,"vector":[1]}]}',
    '{"items":[{"index":"0","vector":[1]}]}', '{"items":[{"index":0,"vector":[1e309]}]}',
    '{"items":[{"index":0,"vector":[1]},{"index":0,"vector":[1]}]}',
    '{"items":[{"index":0,"vector":[1]},{"index":2,"vector":[1]}]}',
    '{"items":[{"index":0,"vector":[1]},{"index":1,"vector":[1,2]}]}',
    '{"items":[],"x":NaN}', '{"items":[],"x":-Infinity}', '{"items":[]} x', '{"items":[],}',
    '\ufeff{"items":[]}', f'{{"items":[{{"index":0,"vector":[{"9" * 5000}]}}]}}',
]  # fmt: skip


@pytest.mark.parametrize("text", IRREGULAR)
def test_irregular_answers_are_refused(text):
    with pytest.raises(VectorError):
        vectors_to_text(text.encode())
    assert same(text.encode())


REGULAR = [
    '{"items":[]}',
    '{"items":[{"index":-0,"vector":[1]}]}',
    '{"items":[{"index":5,"index":0,"vector":"x","vector":[1]}]}',
    '{"items":3,"items":[{"index":0,"vector":[1]}]}',
    '{"\\u0069tems":[{"inde\\u0078":0,"vector":[1],"n":{"index":4}}],"index":9}',
    '{"items":[{"index":0,"vector":[1]}],"x":' + "[" * 250 + "]" * 250 + "}",
    '{"items":[{"index":0,"vector":[1]}],"x":' + "9" * 700 + "}",
    ' {"x":{"items":7} , "items" : [ { "vector" : [ 1 , 2 ] , "index" : 0 } ] }\r\n',
]


@pytest.mark.parametrize("text", REGULAR)
def test_unusual_but_regular_answers_are_read(text):
    assert isinstance(vectors_to_text(text.encode()), list)
    assert same(text.encode())


def test_every_prefix_deletion_and_changed_byte():
    data = b'{"items":[{"index":1,"vector":[1,-2.5e0]},{"index":0,"vector":[0,3]}],"n":{}}'
    for at in range(len(data)):
        assert same(data[:at])
        assert same(data[:at] + data[at + 1 :])
        for byte in (*range(128), 0x80, 0xC3, 0xFF):
            changed = data[:at] + bytes((byte,)) + data[at + 1 :]
            assert same(changed), changed
    assert same(data.replace(b"n", b"\xff")) and same(data + b"\0")


def test_dims_that_no_vector_has():
    for dims in (3, 2**31, 10**30):
        with pytest.raises(VectorError):
            vectors_to_text(answer(["1", "2"]), dims=dims)
        assert vectors_to_text(b'{"items":[]}', dims=dims) == []


@pytest.mark.parametrize(
    "options", [{"dims": 0}, {"dims": -1}, {"dims": 1.0}, {"dims": True}]
    + [{"decimals": wrong} for wrong in (0, 13, 6.0, "6", None, True)],
)  # fmt: skip
def test_wrong_options_are_a_plain_value_error(options):
    with pytest.raises(ValueError) as caught:
        vectors_to_text(b"damaged", **options)
    assert not isinstance(caught.value, VectorError)


def test_text_instead_of_bytes_is_a_type_error():
    for data in ('{"items":[]}', None, 5):
        with pytest.raises(TypeError):
            vectors_to_text(data)


def test_threads_do_not_disturb_each_other():
    answers = [vector_answer(4, 50, seed=seed) for seed in range(6)]
    expected = [reference.vectors_to_text(data, normalize=True) for data in answers]
    results = [None] * len(answers)
    barrier = threading.Barrier(len(answers), timeout=10)

    def work(place):
        barrier.wait()
        for _ in range(10):
            results[place] = vectors_to_text(answers[place], normalize=True)

    threads = [threading.Thread(target=work, args=(n,), daemon=True) for n in range(len(answers))]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(10)
    assert results == expected


def test_an_ordinary_answer_never_reaches_the_python_path(route, monkeypatch):
    if route == "python":
        pytest.skip("about the extension")
    monkeypatch.setattr(optimized, "_in_python", None)
    assert vectors_to_text(answer(["3", "4"]), normalize=True, decimals=1) == ["[0.6,0.8]"]
