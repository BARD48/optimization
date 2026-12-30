"""The audit must see what it promises to see; a check that never fails is no check."""

import pytest

from velopt import check

GOOD = '"""Doc."""\n\n\ndef work(x):\n    return x + 1\n'


def _problems(text, standalone=True):
    return list(check.source_problems("sample.py", text, standalone=standalone))


def test_a_finished_module_passes():
    assert _problems(GOOD) == []


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ('"""Doc."""\nVALUE = 1\n', "holds no function"),
        ("def later(x):\n    pass\n", "later does nothing"),
        ('def later(x):\n    """Some day."""\n    ...\n', "later does nothing"),
        (GOOD + "# TO" + "DO: finish\n", "unfinished"),
        ("from velopt.bench import Suite\n" + GOOD, "must stand alone but imports velopt.bench"),
        ("import experiments.memory\n" + GOOD, "must stand alone"),
        ("from . import baseline\n" + GOOD, "must stand alone"),
        ("from velopt import catalog\n" + GOOD, "must stand alone"),
    ],
)
def test_unfinished_or_dependent_code_is_reported(text, message):
    assert any(message in problem for problem in _problems(text))


def test_what_is_allowed():
    accelerated = "try:\n    from velopt import _native\nexcept ImportError:\n    _native = None\n"
    assert _problems(accelerated + GOOD) == []
    assert _problems("from velopt.bench import Suite\n" + GOOD, standalone=False) == []
    protocol = (
        "from typing import Protocol\n\n\nclass Reader(Protocol):\n"
        "    def read(self) -> bytes: ...\n\n\n"
    )
    assert _problems(protocol + GOOD) == []
    generic = protocol.replace("(Protocol)", "(typing.Protocol[T])")
    assert _problems(generic + GOOD) == []


def test_a_readme_needs_every_section_and_working_links(tmp_path):
    readme = tmp_path / "README.md"
    assert list(check.readme_problems("x", readme)) == ["x: no README.md"]
    sections = "\n\n".join(f"## {heading}\n\ntext" for heading in check.HEADINGS)
    readme.write_text(f"# Title\n\n{sections}\n", encoding="utf-8")
    assert list(check.readme_problems("x", readme)) == []
    readme.write_text(f"# Title\n\n{sections}\n[gone](gone.md)\n", encoding="utf-8")
    assert ["gone.md" in p for p in check.readme_problems("x", readme)] == [True]
    readme.write_text(f"# Title\n\n{sections}".replace("## Tests", "## Other"), encoding="utf-8")
    assert list(check.readme_problems("x", readme)) == ["x: README has no section 'Tests'"]


def test_a_missing_technique_folder_is_reported(monkeypatch):
    from velopt import catalog

    (ghost,) = catalog.parse(
        '[[technique]]\nid = "memory.ghost"\ntitle = "t"\nproblem = "p"\nuse_when = "u"\n'
        'avoid_when = "a"\nlimits = "l"\n'
    )
    monkeypatch.setattr(catalog, "load", lambda: (ghost,))
    problems = check.check_all(run_examples=False)
    assert "memory.ghost: its folder is missing" in problems
    assert "velopt/imaging/direct_png: not in catalog.toml" in problems
    assert any(problem.startswith("CATALOG.md is not") for problem in problems)
