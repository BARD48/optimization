import pytest

from experiments.native.per_step_calls import (
    VectorError,
    baseline,
    optimized,
    vectors_to_text_by_steps,
)
from velopt.bench.data import vector_answer
from velopt.native.fused_vectors import optimized as fused
from velopt.vectors import vectors_to_text


@pytest.fixture(params=["extension", "python"], autouse=True)
def route(request, monkeypatch):
    if request.param == "python":
        monkeypatch.setattr(optimized, "_native", None)
        monkeypatch.setattr(fused, "_native", None)
    elif optimized._native is None:
        pytest.skip("the compiled extension velopt._native is not installed")
    return request.param


def outcome(function, data, **options):
    try:
        return function(data, **options)
    except ValueError as error:
        return type(error).__name__


@pytest.mark.parametrize("normalize", [False, True])
@pytest.mark.parametrize("decimals", [1, 6, 12])
def test_the_steps_give_the_text_of_the_fused_call(normalize, decimals):
    options = {"normalize": normalize, "decimals": decimals}
    for shape in ((1, 1), (3, 17), (12, 64)):
        data = vector_answer(*shape)
        texts = vectors_to_text_by_steps(data, **options)
        assert texts == baseline.vectors_to_text(data, **options)
        assert texts == vectors_to_text(data, **options)


@pytest.mark.parametrize(
    "vector",
    ["0,0", "-0,-0.0", "1e-200,1", "0.125,0.375", "1e200,1", "1e400", "", "1,null", "true", '"1"',
     "NaN", "[1]", "9007199254740993", "9" * 400, "1,2.", "5e-324,-5e-324"],
)  # fmt: skip
def test_every_kind_of_vector(vector):
    data = f'{{"items":[{{"index":0,"vector":[{vector}]}}]}}'.encode()
    for normalize in (False, True):
        expected = outcome(vectors_to_text, data, normalize=normalize)
        assert outcome(vectors_to_text_by_steps, data, normalize=normalize) == expected
        assert outcome(baseline.vectors_to_text, data, normalize=normalize) == expected


@pytest.mark.parametrize(
    "text",
    ["", "[]", "{}", '{"items":[1]}', '{"items":[{}]}', '{"items":[{"index":1,"vector":[1]}]}',
     '{"items":[{"index":0,"vector":[1]},{"index":0,"vector":[1]}]}',
     '{"items":[{"index":0,"vector":[1]},{"index":1,"vector":[1,2]}]}',
     '{"items":[{"index":0},{"index":1,"vector":[1,2]}]}', '{"items":[],"x":NaN}',
     '\ufeff{"items":[]}', '{"items":[]}x'],
)  # fmt: skip
def test_irregular_answers_are_refused(text):
    with pytest.raises(VectorError):
        vectors_to_text_by_steps(text.encode())


def test_no_items_and_wrong_decimals():
    assert vectors_to_text_by_steps(b'{"items":[]}', normalize=True) == []
    for decimals in (0, 13, 2.0, True):
        with pytest.raises(ValueError) as caught:
            vectors_to_text_by_steps(b"damaged", decimals=decimals)
        assert not isinstance(caught.value, VectorError)


def test_all_three_steps_are_compiled(route, monkeypatch):
    if route == "python":
        pytest.skip("about the extension")
    monkeypatch.setattr(optimized, "_python_steps", None)
    data = b'{"items":[{"index":0,"vector":[3,4]}]}'
    assert vectors_to_text_by_steps(data, normalize=True, decimals=1) == ["[0.6,0.8]"]
