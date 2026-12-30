"""Code shown in documents runs as it stands."""

import re
import subprocess
import sys
from pathlib import Path

import pytest

from velopt import catalog

ROOT = Path(__file__).resolve().parents[2]
BLOCK = re.compile(r"^```python\n(.*?)^```", re.MULTILINE | re.DOTALL)


def _usage(text: str) -> str:
    """The Python blocks of the Usage section, in order, as one program."""
    section = re.search(r"^## Usage\n(.*?)(?=^## )", text, re.MULTILINE | re.DOTALL)
    assert section, "no Usage section"
    return "\n".join(BLOCK.findall(section.group(1)))


def _folder(entry: catalog.Technique) -> Path:
    parts = entry.module.split(".")
    return ROOT.joinpath(*parts) if entry.is_experiment else ROOT.joinpath("src", *parts)


def _execute(code: str, name: str, cwd: Path) -> None:
    """Run in this process: a fresh one for each of the snippets would cost minutes."""
    scope = {"__name__": "__main__", "__file__": name}
    here = Path.cwd()
    try:
        import os

        os.chdir(cwd)
        exec(compile(code, name, "exec"), scope)
    finally:
        os.chdir(here)


@pytest.mark.parametrize("entry", catalog.load(), ids=lambda entry: entry.id)
def test_the_usage_snippet_runs(entry, tmp_path, capsys):
    missing = catalog.missing_extras(entry)
    if missing or entry.services:
        pytest.skip(f"needs {', '.join((*missing, *entry.services))}")
    code = _usage((_folder(entry) / "README.md").read_text(encoding="utf-8"))
    assert code.strip(), "the Usage section shows no Python"
    assert "velopt" in code or "experiments" in code
    _execute(code, f"{entry.id} README", tmp_path)


def _documents():
    return [p for p in (ROOT / "README.md", *sorted((ROOT / "docs").rglob("*.md"))) if p.is_file()]


@pytest.mark.parametrize("path", _documents(), ids=lambda path: path.name)
def test_python_in_the_guides_runs(path, tmp_path):
    for number, code in enumerate(BLOCK.findall(path.read_text(encoding="utf-8")), 1):
        _execute(code, f"{path.name} block {number}", tmp_path)


@pytest.mark.parametrize("path", sorted((ROOT / "examples").glob("*.py")), ids=lambda p: p.stem)
def test_the_examples_run(path, tmp_path):
    done = subprocess.run(
        [sys.executable, str(path)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=120,
        cwd=tmp_path,
    )
    assert done.returncode == 0, done.stderr
    assert done.stdout.strip()
