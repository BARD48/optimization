"""Domains offer names without loading the techniques behind them."""

import subprocess
import sys

import pytest

import velopt.imaging


def _run(code):
    done = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=60)
    assert done.returncode == 0, done.stderr
    return done.stdout.split()


def test_importing_the_package_loads_nothing_else():
    assert _run(
        "import sys, velopt; print([m for m in sys.modules if m.startswith('velopt.')])"
    ) == ["[]"]


def test_a_technique_loads_when_its_name_is_first_used():
    code = (
        "import sys, velopt.imaging as d; k='velopt.imaging.direct_png';"
        "print(k in sys.modules); d.encode_png; print(k in sys.modules);"
        "print('encode_png' in vars(d))"
    )
    assert _run(code) == ["False", "True", "True"]


def test_an_unknown_name_is_an_attribute_error():
    with pytest.raises(AttributeError, match="no_such_name"):
        velopt.imaging.no_such_name  # noqa: B018


def test_the_names_are_listed():
    assert "encode_png" in velopt.imaging.__all__
    assert "encode_png" in dir(velopt.imaging)


def test_a_function_named_like_its_technique_is_the_function_whatever_came_first():
    code = (
        "import velopt.serialization.extract_field.optimized;"
        "from velopt.serialization.extract_field import baseline;"
        "from velopt.serialization import extract_field;"
        "import velopt.serialization as domain;"
        "print(callable(extract_field), domain.extract_field is extract_field)"
    )
    assert _run(code) == ["True", "True"]
