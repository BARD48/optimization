import getpass
import json
import platform
from dataclasses import replace

import pytest

from velopt.measurement.comparable_runs import (
    NotComparable,
    RunManifest,
    compare_manifests,
    digest_data,
    optimized,
)
from velopt.measurement.comparable_runs.baseline import same_series

BASE = RunManifest(
    data=digest_data([b"rows"]),
    settings={"workers": 4, "metric": "cosine", "ratio": 0.5, "cache": True},
    versions={"python": "3.12.1", "library": "2.1"},
    machine={"system": "Linux", "architecture": "x86_64", "processors": 8},
)
FIELDS = [
    *(f"settings.{name}" for name in BASE.settings),
    *(f"versions.{name}" for name in BASE.versions),
    *(f"machine.{name}" for name in BASE.machine),
]


def changed(name, value):
    """The stored text of BASE with one field changed, or taken away for ``...``."""
    body = json.loads(BASE.to_json())
    *path, last = name.split(".", 1)
    place = body[path[0]] if path else body
    if value is ...:
        del place[last]
    else:
        place[last] = value
    return json.dumps(body)


def test_equal_runs_are_comparable_also_after_storing():
    for other in (BASE, BASE.to_json(), replace(BASE)):
        result = compare_manifests(BASE, other)
        assert result.comparable and result.reasons == result.allowed == ()
        result.require()


def test_the_order_of_the_settings_does_not_matter():
    turned = replace(BASE, settings=dict(reversed(BASE.settings.items())))
    assert turned.to_json() == BASE.to_json() and "\n" not in BASE.to_json()


@pytest.mark.parametrize("name", ["data", *FIELDS])
def test_any_single_difference_is_a_reason_unless_it_is_allowed(name):
    other = changed(name, digest_data([b"other"]) if name == "data" else "something else")
    for pair in ((BASE, other), (other, BASE)):
        result = compare_manifests(*pair)
        assert not result.comparable and len(result.reasons) == 1
        assert result.reasons[0].startswith(f"{name}: ")
        with pytest.raises(NotComparable, match=name):
            result.require()
        result = compare_manifests(*pair, allow=[name])
        assert result.comparable and len(result.allowed) == 1


@pytest.mark.parametrize("name", ["data", *FIELDS])
@pytest.mark.parametrize("missing", [..., None])
def test_a_missing_field_is_never_comparable(name, missing):
    other = changed(name, missing)
    assert compare_manifests(BASE, other).reasons == (f"{name} is missing in the second run",)
    assert compare_manifests(other, BASE).reasons == (f"{name} is missing in the first run",)
    # Not even when it may differ: nobody knows what it was.
    assert not compare_manifests(BASE, other, allow=[name]).comparable


@pytest.mark.parametrize("part", ["data", "settings", "versions", "machine"])
def test_what_both_runs_leave_out_is_missing_too(part):
    without = changed(part, ...)
    reasons = compare_manifests(without, without).reasons
    assert reasons == (f"{part} is missing in both runs",)
    if part != "data":
        assert f"{part} is missing in the second run" in compare_manifests(BASE, without).reasons


def test_all_reasons_are_given_at_once():
    other = replace(BASE, data=digest_data([]), settings={**BASE.settings, "workers": 8, "new": 1})
    reasons = compare_manifests(BASE, other, allow=["settings.workers"]).reasons
    assert [reason.split()[0].rstrip(":") for reason in reasons] == ["data", "settings.new"]


@pytest.mark.parametrize(("a", "b"), [(1, True), (0, False), (1, 1.0), (1, "1"), (0.5, "0.5")])
def test_values_of_different_kinds_are_different(a, b):
    first, second = (replace(BASE, settings={"x": value}) for value in (a, b))
    assert not compare_manifests(first, second).comparable


def test_a_misspelt_permission_is_an_error():
    for allow in (["settings.worker"], ["workers"], ["settings"]):
        with pytest.raises(ValueError, match="no run has"):
            compare_manifests(BASE, BASE, allow=allow)
    with pytest.raises(ValueError, match="list of names"):
        compare_manifests(BASE, BASE, allow="data")


def test_file_names_hide_what_differs():
    assert same_series("search-2024-05-01.json", "search-2024-05-08.json")
    assert not same_series("search-2024-05-01.json", "store-2024-05-01.json")


def test_the_digest_sees_content_order_and_borders():
    digests = [
        digest_data(parts)
        for parts in ([], [b""], [b"ab"], [b"a", b"b"], [b"b", b"a"], [b"ab", b""])
    ]
    assert len(set(digests)) == len(digests)
    assert digest_data([b"a", b"b"]) == digest_data(iter([b"a", bytearray(b"b")]))


@pytest.mark.parametrize(
    "value",
    [
        "/home/somebody/data",
        "--input /srv/data",
        "file=/etc/hosts",
        "C:\\Users\\somebody",
        "d:/data",
        "\\\\server\\share",
        "~/data",
        "https://api.example.test/v1",
    ],
)
def test_paths_and_addresses_are_refused(value):
    with pytest.raises(ValueError, match=r"settings\.input looks like (a path|an address)"):
        replace(BASE, settings={"input": value})


@pytest.mark.parametrize("value", ["a/b", "and/or", "50 %", "x: y", "~10", "text/plain", "", "1:2"])
def test_harmless_text_is_accepted(value):
    assert replace(BASE, settings={"x": value}).settings == {"x": value}


def test_the_names_of_the_machine_and_its_user_are_refused(monkeypatch):
    monkeypatch.setattr(platform, "node", lambda: "Build-07.example.test")
    monkeypatch.setattr(getpass, "getuser", lambda: "Somebody")
    for value in ("build-07", "on BUILD-07.example.test", "run by somebody", "somebody"):
        with pytest.raises(ValueError, match="name of this machine or its user"):
            replace(BASE, settings={"x": value})
    with pytest.raises(ValueError, match="name of this machine"):
        replace(BASE, settings={"somebody": 1})
    assert replace(BASE, settings={"x": "build-08"}).settings == {"x": "build-08"}


def test_a_user_without_a_name_is_no_problem(monkeypatch):
    def nobody():
        raise KeyError("uid not found")

    monkeypatch.setattr(getpass, "getuser", nobody)
    assert replace(BASE).data == BASE.data


def test_the_machine_is_described_as_a_class():
    made = RunManifest(data=BASE.data, settings={})
    assert set(made.machine) == {"system", "architecture", "processors"}
    assert made.versions == {"python": platform.python_version()}
    text = made.to_json().lower()
    assert not any(f'"{name}"' in text for name in optimized._names_of_this_machine())


@pytest.mark.parametrize(
    ("change", "reason"),
    [
        ({"data": "rows.csv"}, "digest in hexadecimal"),
        ({"data": ""}, "digest in hexadecimal"),
        ({"settings": {"x": None}}, "settings.x must be text"),
        ({"settings": {"x": [1]}}, "settings.x must be text"),
        ({"settings": {1: 1}}, "names must be text"),
        ({"versions": {"x": float("nan")}}, "versions.x must be finite"),
        ({"machine": {"x": float("inf")}}, "machine.x must be finite"),
    ],
)
def test_impossible_values_are_refused(change, reason):
    with pytest.raises(ValueError, match=reason):
        replace(BASE, **change)


@pytest.mark.parametrize("text", ["", "[]", "7", "{"])
def test_text_that_is_no_manifest_is_refused(text):
    with pytest.raises(ValueError):
        compare_manifests(BASE, text)
