import dataclasses
import math
import random
from dataclasses import dataclass, field
from typing import Literal

import pytest

from velopt.reliability.fixed_limits import OptionRefused, fixed, merge_options, only_down, only_up


@dataclass(frozen=True)
class Network:
    timeout_s: float = only_down(30.0)
    hosts: frozenset[str] = only_down(frozenset({"a", "b"}))
    blocked: frozenset[str] = only_up(frozenset({"x"}))


@dataclass(frozen=True)
class Settings:
    language: str = "en"
    size: int = 20
    ratio: float = 0.5
    max_rows: int = only_down(1000)
    min_length: int = only_up(8)
    hide_names: bool = only_up(True)
    downloads: bool = only_down(True)
    region: str = fixed("north")
    max_bytes: int | None = only_down(None)
    min_age: int | None = only_up(18)
    order: Literal["new", "old"] = "new"
    tags: tuple[str, ...] = ()
    network: Network = field(default_factory=Network)


BASE = Settings()


def merged(**options):
    return merge_options(BASE, options)


@pytest.mark.parametrize(
    "options",
    [
        {"language": "de"},
        {"size": 10_000},
        {"max_rows": 1000},
        {"max_rows": 1},
        {"min_length": 12},
        {"hide_names": True},
        {"downloads": False},
        {"region": "north"},
        {"max_bytes": 5},
        {"max_bytes": None},
        {"min_age": 21},
        {"order": "old"},
    ],
)
def test_options_within_the_rules(options):
    result = merged(**options)
    assert dataclasses.asdict(result) == {**dataclasses.asdict(BASE), **options}


@pytest.mark.parametrize(
    ("options", "path"),
    [
        ({"max_rows": 1001}, "max_rows"),
        ({"min_length": 7}, "min_length"),
        ({"min_length": -8}, "min_length"),
        ({"hide_names": False}, "hide_names"),
        ({"region": "south"}, "region"),
        ({"region": ""}, "region"),
        ({"min_age": None}, "min_age"),
        ({"min_age": 17}, "min_age"),
        ({"network": {"timeout_s": 30.001}}, "network.timeout_s"),
        ({"network": {"hosts": ["a", "c"]}}, "network.hosts"),
        ({"network": {"blocked": []}}, "network.blocked"),
        ({"network": {"blocked": ["y"]}}, "network.blocked"),
    ],
)
def test_no_limit_can_be_widened(options, path):
    with pytest.raises(OptionRefused, match="is refused") as caught:
        merged(language="de", **options)
    assert caught.value.path == path and str(caught.value).startswith(f"{path}: ")


@pytest.mark.parametrize(
    ("options", "path"),
    [
        ({"size": True}, "size"),
        ({"size": "5"}, "size"),
        ({"size": 5.0}, "size"),
        ({"size": None}, "size"),
        ({"max_rows": False}, "max_rows"),
        ({"max_rows": "1"}, "max_rows"),
        ({"max_rows": [1]}, "max_rows"),
        ({"max_bytes": True}, "max_bytes"),
        ({"max_bytes": 1.5}, "max_bytes"),
        ({"hide_names": 1}, "hide_names"),
        ({"hide_names": "true"}, "hide_names"),
        ({"ratio": math.nan}, "ratio"),
        ({"ratio": math.inf}, "ratio"),
        ({"ratio": -math.inf}, "ratio"),
        ({"ratio": 10**400}, "ratio"),
        ({"ratio": True}, "ratio"),
        ({"ratio": "0.1"}, "ratio"),
        ({"language": 5}, "language"),
        ({"language": b"en"}, "language"),
        ({"order": "random"}, "order"),
        ({"tags": "abc"}, "tags"),
        ({"tags": ["a", 1]}, "tags"),
        ({"network": {"timeout_s": math.nan}}, "network.timeout_s"),
        ({"network": {"hosts": "a"}}, "network.hosts"),
        ({"network": {"hosts": {"a": 1}}}, "network.hosts"),
        ({"network": 5}, "network"),
        ({"network": None}, "network"),
        ({"network": [("timeout_s", 5)]}, "network"),
        ({"unknown": 1}, "unknown"),
        ({"Size": 1}, "Size"),
        ({5: 1}, "5"),
        ({"network": {"time_out": 1}}, "network.time_out"),
        ({"network.timeout_s": 1}, "network.timeout_s"),
        ({"__class__": 1}, "__class__"),
    ],
)
def test_wrong_types_and_names_are_refused(options, path):
    with pytest.raises(OptionRefused) as caught:
        merge_options(BASE, options)
    assert caught.value.path == path


def test_a_whole_number_is_good_for_a_float():
    result = merged(ratio=1, network={"timeout_s": 5})
    assert (type(result.ratio), result.ratio) == (float, 1.0)
    assert (type(result.network.timeout_s), result.network.timeout_s) == (float, 5.0)


def test_lists_become_what_the_field_needs():
    result = merged(tags=["a", "b"], network={"hosts": ["b"], "blocked": {"x", "y"}})
    assert result.tags == ("a", "b")
    assert result.network.hosts == frozenset("b") and result.network.blocked == frozenset("xy")
    assert merged(network={"hosts": []}).network.hosts == frozenset()


def test_the_rest_of_a_nested_setting_stays():
    result = merged(network={"timeout_s": 5})
    assert result.network == dataclasses.replace(BASE.network, timeout_s=5.0)
    assert merged(network={}) == BASE == merged()


def test_the_base_is_never_changed_and_the_result_is_frozen():
    before = dataclasses.asdict(BASE)
    result = merged(max_rows=5, tags=["a"], network={"timeout_s": 5})
    with pytest.raises(OptionRefused):
        merged(max_rows=5, language="de", region="south")
    assert dataclasses.asdict(BASE) == before
    with pytest.raises(dataclasses.FrozenInstanceError):
        result.max_rows = 10**6
    with pytest.raises(dataclasses.FrozenInstanceError):
        result.network.timeout_s = 99


def test_later_layers_can_only_narrow_what_earlier_ones_left():
    customer = merged(max_rows=100, max_bytes=5000, network={"hosts": ["a"]})
    assert merge_options(customer, {"max_rows": 50}).max_rows == 50
    for wider in ({"max_rows": 500}, {"max_bytes": None}, {"network": {"hosts": ["b"]}}):
        with pytest.raises(OptionRefused):
            merge_options(customer, wider)


def test_random_merges_never_widen():
    pick = random.Random(2)
    for _ in range(100):
        settings = BASE
        for _ in range(10):
            options = {"max_rows": pick.randint(0, 1200), "min_length": pick.randint(0, 20)}
            options["hide_names"] = pick.random() < 0.9
            try:
                new = merge_options(settings, options)
            except OptionRefused:
                continue
            assert new.max_rows <= settings.max_rows and new.min_length >= settings.min_length
            assert new.hide_names
            settings = new


def test_checks_of_the_settings_themselves_name_the_place():
    @dataclass(frozen=True)
    class Inner:
        low: int = 1
        high: int = 5

        def __post_init__(self):
            if self.low > self.high:
                raise ValueError("low is above high")

    @dataclass(frozen=True)
    class Outer:
        range: Inner = field(default_factory=Inner)

    with pytest.raises(OptionRefused, match="range: low is above high"):
        merge_options(Outer(), {"range": {"low": 9}})


def test_a_fixed_group_and_a_whole_number_as_the_default():
    @dataclass(frozen=True)
    class Fixed:
        network: Network = fixed(default_factory=Network)  # noqa: RUF009
        timeout_s: float = fixed(30)
        derived: int = field(default=1, init=False)

    assert merge_options(Fixed(), {"network": {"timeout_s": 30}, "timeout_s": 30}) == Fixed()
    for options in ({"network": {"timeout_s": 5}}, {"timeout_s": 31}, {"derived": 2}):
        with pytest.raises(OptionRefused):
            merge_options(Fixed(), options)


def test_long_values_make_short_messages():
    with pytest.raises(OptionRefused) as caught:
        merged(size="x" * 10_000)
    assert len(str(caught.value)) < 200
    with pytest.raises(OptionRefused) as caught:
        merge_options(BASE, {"y" * 10_000: 1})
    assert len(str(caught.value)) < 200


def test_mistakes_in_the_program_are_type_errors():
    @dataclass
    class Changeable:
        size: int = 1

    @dataclass(frozen=True)
    class Odd:
        raw: bytes = b""
        name: str = only_down("a")

    with pytest.raises(TypeError, match="frozen"):
        merge_options(Changeable(), {"size": 1})
    with pytest.raises(TypeError, match="frozen"):
        merge_options(Settings, {})
    with pytest.raises(TypeError, match="not supported"):
        merge_options(Odd(), {"raw": b"x"})
    with pytest.raises(TypeError, match="only down"):
        merge_options(Odd(), {"name": "b"})
    with pytest.raises(OptionRefused, match="options"):
        merge_options(BASE, None)


def test_other_arguments_of_field_still_work():
    @dataclass(frozen=True)
    class More:
        limit: int = only_down(5, metadata={"unit": "rows"}, repr=False)
        needed: int = only_up(kw_only=True)

    settings = More(needed=1)
    assert "limit" not in repr(settings)
    assert dataclasses.fields(settings)[0].metadata["unit"] == "rows"
    assert merge_options(settings, {"needed": 2, "limit": 4}) == More(4, needed=2)
