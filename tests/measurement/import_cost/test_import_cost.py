import importlib

import pytest

from velopt.measurement import import_cost as from_domain
from velopt.measurement.import_cost import baseline, import_cost

MODULES = {
    "velopt_t_plain": "",
    "velopt_t_chain": "import velopt_t_plain, velopt_t_large\n",
    "velopt_t_large": "BLOCK = b'x' * (40 << 20)\n",
    "velopt_t_noisy": "import sys\nprint('velopt', 1, 2)\nsys.stdout = None\n",
    "velopt_t_raises": "raise RuntimeError('broken inside')\n",
    "velopt_t_leaves": "import os\nos._exit(3)\n",
    "velopt_t_exits": "raise SystemExit('go away')\n",
    "velopt_t_hangs": "import threading\nthreading.Event().wait(60)\n",
}


@pytest.fixture(autouse=True)
def folder(tmp_path, monkeypatch):
    """The child looks for modules in the current folder, like any ``python -c``."""
    for name, text in MODULES.items():
        (tmp_path / f"{name}.py").write_text(text)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("PYTHONDONTWRITEBYTECODE", "1")
    monkeypatch.delenv("PYTHONSAFEPATH", raising=False)


def test_a_module_and_what_it_pulls_in_are_counted_with_their_memory():
    cost = import_cost("velopt_t_chain", runs=1)
    assert cost.error is None and cost.modules == 3 and cost.seconds > 0
    assert cost.peak_bytes is None or 30 << 20 < cost.peak_bytes < 100 << 20


def test_what_this_process_has_loaded_does_not_matter():
    importlib.import_module("xml.dom.minidom")
    assert baseline.import_cost("xml.dom.minidom").modules == 0
    assert import_cost("xml.dom.minidom", runs=1).modules >= 3


def test_output_of_the_module_does_not_disturb():
    cost = import_cost("velopt_t_noisy", runs=1)
    assert cost.error is None and cost.modules == 1


@pytest.mark.parametrize(
    ("name", "error"),
    [
        ("velopt_t_raises", "RuntimeError: broken inside"),
        ("velopt_t_leaves", "ended with code 3"),
        ("velopt_t_exits", "go away"),
        ("velopt_t_missing", "No module named 'velopt_t_missing'"),
    ],
)
def test_a_failing_import_is_reported(name, error):
    cost = import_cost(name)
    assert error in cost.error
    assert (cost.seconds, cost.peak_bytes, cost.modules) == (None, None, None)


def test_an_error_is_plain_text_where_colours_are_forced(monkeypatch):
    monkeypatch.setenv("FORCE_COLOR", "1")
    monkeypatch.setenv("PYTHON_COLORS", "1")
    assert import_cost("velopt_t_raises").error == "RuntimeError: broken inside"


def test_an_import_that_hangs_is_ended():
    assert import_cost("velopt_t_hangs", timeout=0.7).error == "not imported within 0.7 s"


@pytest.mark.parametrize("name", ["", "a b", "os; print(1)", "..x", "a.", "a-b", "1a"])
def test_only_module_names_are_accepted(name):
    with pytest.raises(ValueError, match="module name"):
        import_cost(name)


def test_wrong_options_are_refused():
    with pytest.raises(ValueError, match="runs"):
        import_cost("json", runs=0)
    with pytest.raises(ValueError, match="timeout"):
        import_cost("json", timeout=0)


def test_the_baseline_reports_a_missing_module_too():
    assert "ModuleNotFoundError" in baseline.import_cost("velopt_t_nowhere").error


def test_the_domain_offers_the_function_and_not_its_folder():
    assert from_domain is import_cost
