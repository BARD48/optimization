import ast
import re
import subprocess
import textwrap

import pytest

from velopt.measurement.mutation_check import CheckFails, baseline, optimized, survivors
from velopt.measurement.mutation_check.benchmark import CHECKS, SUBJECT, write_modules

SAMPLE = '''
"""Text is not changed: 1 + 1."""
from typing import TYPE_CHECKING, Literal

LIMIT: Literal[3] = 3

if TYPE_CHECKING:
    OTHER = 4


class Box:
    size = 2

    def fits(self, items: "list[1]", spare=0) -> Literal[5]:
        """Not changed either: a < b."""
        return len(items) + spare <= self.size and not self.closed

    def closed(self):
        def inner(x):
            return -x if x is not None else True

        return inner


def nothing():
    return "text"


if __name__ == "__main__":
    print(1 + 1)
'''
NAMES = [
    "<module>: LIMIT: Literal[3] = 3 -> LIMIT: Literal[3] = 4",
    "Box: size = 2 -> size = 3",
    "Box.fits: 0 -> 1",
    "Box.fits: len(items) + spare <= self.size and (not self.closed)"
    " -> len(items) + spare <= self.size or not self.closed",
    "Box.fits: len(items) + spare <= self.size -> len(items) + spare < self.size",
    "Box.fits: len(items) + spare -> len(items) - spare",
    "Box.fits: not self.closed -> not not self.closed",
    "Box.closed.inner: x is not None -> x is None",
    "Box.closed.inner: -x -> +x",
    "Box.closed.inner: -x if x is not None else True -> -x if x is not None else False",
]


def names(source, functions=None):
    return [mutant.name for mutant, _ in optimized._mutants(ast.parse(source), functions)]


def test_the_faults_are_those_expected_and_in_the_order_of_the_source():
    assert names(SAMPLE) == NAMES
    assert names(SAMPLE, ["Box.closed"]) == NAMES[7:]
    assert names(SAMPLE, {"Box"}) == NAMES[1:]


def test_every_changed_source_compiles_and_differs_from_the_original_and_the_others():
    tree = ast.parse(SAMPLE)
    clean = ast.unparse(tree)
    texts = [text for _, text in optimized._mutants(tree, None)]
    assert ast.unparse(tree) == clean  # every change was taken back
    assert len({clean, *texts}) == len(texts) + 1
    for text in texts:
        compile(text, "sample", "exec")


@pytest.mark.parametrize(
    "operator",
    [
        "+",
        "-",
        "*",
        "//",
        "/",
        "%",
        "**",
        "<<",
        ">>",
        "&",
        "|",
        "^",
        "<",
        "<=",
        ">",
        ">=",
        "==",
        "!=",
    ],
)
def test_every_operator_becomes_another_one(operator):
    ((_, text),) = optimized._mutants(ast.parse(f"x = a {operator} b"), None)
    changed = re.fullmatch(r"x = a (\S+) b", text)
    assert changed and changed[1] != operator


def test_each_place_of_a_chain_and_each_repeated_expression_has_its_own_name():
    assert names("x = a < b < c") == [
        "<module>: a < b < c -> a <= b < c",
        "<module>: a < b < c -> a < b <= c",
    ]
    assert names("def f():\n  x = a + b\n  x = a + b") == [
        "f: a + b -> a - b",
        "f: a + b -> a - b #2",
    ]


@pytest.fixture
def modules(tmp_path):
    write_modules(tmp_path, functions=1)
    return tmp_path


def test_a_weak_check_passes_and_misses_the_border(modules, monkeypatch):
    monkeypatch.syspath_prepend(str(modules))
    source = (modules / f"{SUBJECT}.py").read_bytes()
    assert baseline.passes(f"{CHECKS}:weak")
    report = survivors(SUBJECT, f"{CHECKS}:weak", workers=3)
    assert [str(mutant) for mutant in report.survived] == [
        "line 4, discount_0: count >= 10 -> count > 10",
        "line 4, discount_0: count >= 10 -> count >= 11",
    ]
    assert len(report.caught) == 4 and not report.timed_out
    assert (modules / f"{SUBJECT}.py").read_bytes() == source


def write(folder, subject, check):
    (folder / "subject_code.py").write_text(textwrap.dedent(subject))
    body = f"def check():\n{textwrap.indent(textwrap.dedent(check), '    ')}"
    (folder / "subject_check.py").write_text(body)
    return {"module": "subject_code", "check": "subject_check:check", "path": [folder]}


def test_a_thorough_check_catches_what_can_be_caught_and_the_rest_is_excluded(tmp_path):
    arguments = write(
        tmp_path,
        "def positive(numbers):\n    return sum(n for n in numbers if n > 0)\n",
        "import subject_code\nreturn subject_code.positive([1, -3]) == 1\n",
    )
    same = "positive: n > 0 -> n >= 0"  # adding a zero changes nothing
    report = survivors(**arguments, exclude=[same])
    assert not report.survived
    assert [mutant.name for mutant in report.caught] == ["positive: n > 0 -> n > 1"]
    with pytest.raises(ValueError, match="no such mutant: positive: n > 7"):
        survivors(**arguments, exclude=["positive: n > 7"])


def test_a_loop_that_no_longer_ends_is_stopped_and_listed_apart(tmp_path):
    # A pipe tells when the check has begun, so the limit can be short without guessing.
    arguments = write(
        tmp_path,
        "def down(n):\n    while n:\n        n = n - n\n    return n\n",
        "import subject_code\nassert subject_code.down(5) == 0\n",
    )
    real = optimized._run

    def quick(job, text, timeout):
        return real(job, text, 60 if "n - n" in text else 1.5)

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(optimized, "_run", quick)
        report = survivors(**arguments)
    assert [mutant.name for mutant in report.timed_out] == ["down: n - n -> n + n"]
    assert not report.survived and not report.caught


def test_a_module_of_a_package_and_the_package_itself(tmp_path):
    package = tmp_path / "subject_package"
    package.mkdir()
    (package / "__init__.py").write_text("from subject_package.part import two\nONE = 1\n")
    (package / "part.py").write_text("def two():\n    return 2\n")
    (tmp_path / "package_check.py").write_text(
        "import subject_package\n\n\ndef check():\n"
        "    assert subject_package.ONE == 1 and subject_package.two() == 2\n"
    )
    for module in ("subject_package", "subject_package.part"):
        report = survivors(module, "package_check:check", path=[tmp_path])
        assert len(report.caught) == 1 and not report.survived


@pytest.mark.parametrize(
    ("check", "reason"),
    [
        ("import subject_code\nassert subject_code.one() == 7\n", "fails on the unchanged code"),
        ("import subject_code\nreturn False\n", "fails on the unchanged code"),
        ("return False\n", "never imports subject_code"),
        ("pass\n", "never imports subject_code"),
    ],
)
def test_a_check_that_cannot_judge_is_an_error(tmp_path, check, reason):
    arguments = write(tmp_path, "def one():\n    return 1\n", check)
    with pytest.raises(CheckFails, match=reason) as caught:
        survivors(**arguments)
    if "assert" in check:
        assert "AssertionError" in caught.value.__notes__[0]


def test_a_check_that_is_too_slow_for_its_limit_is_an_error(tmp_path):
    arguments = write(tmp_path, "ONE = 1\n", "import time\ntime.sleep(60)\n")
    with pytest.raises(CheckFails, match=r"takes longer than 0\.1 s"):
        survivors(**arguments, timeout=0.1)


def test_the_order_does_not_depend_on_who_finishes_first(modules, monkeypatch):
    codes = {}

    def run(job, text, timeout):
        codes.setdefault(text, len(codes) % 2)
        return codes[text], ""

    monkeypatch.setattr(optimized, "_require_a_working_check", lambda *args: None)
    monkeypatch.setattr(optimized, "_run", run)
    expected = names((modules / f"{SUBJECT}.py").read_text())
    for workers in (1, 5):
        codes.clear()
        report = survivors(SUBJECT, f"{CHECKS}:weak", path=[modules], workers=workers)
        for part in (report.survived, report.caught):
            places = [expected.index(mutant.name) for mutant in part]
            assert places == sorted(places)
        assert len(report.survived) + len(report.caught) == len(expected) == 6


def test_an_interrupt_starts_no_further_process(modules, monkeypatch):
    started = []

    def run(job, text, timeout):
        started.append(text)
        raise KeyboardInterrupt

    monkeypatch.setattr(optimized, "_require_a_working_check", lambda *args: None)
    monkeypatch.setattr(optimized, "_run", run)
    with pytest.raises(KeyboardInterrupt):
        survivors(SUBJECT, f"{CHECKS}:weak", path=[modules])
    assert len(started) < 6


def test_wrong_arguments_are_refused_before_any_process(modules, monkeypatch):
    def never(*args, **kwargs):
        raise AssertionError("no process may be started")

    monkeypatch.setattr(subprocess, "run", never)
    check = f"{CHECKS}:weak"
    for arguments, reason in [
        ({"module": "no_such_module_here"}, "cannot be found"),
        ({"module": "no_such_package_here.part"}, "cannot be found"),
        ({"check": "without_a_function"}, "module:function"),
        ({"check": ":weak"}, "module:function"),
        ({"functions": ["discount_7"]}, "nothing to change in discount_7"),
        ({"functions": []}, "nothing to change"),
        ({"max_mutants": 5}, "6 mutants"),
        ({"max_mutants": 0}, "above 0"),
        ({"workers": 0}, "above 0"),
        ({"timeout": 0}, "above 0"),
    ]:
        with pytest.raises(ValueError, match=reason):
            survivors(**{"module": SUBJECT, "check": check, "path": [modules], **arguments})
    (modules / "empty_module.py").write_text("")
    with pytest.raises(ValueError, match="nothing to change in empty_module"):
        survivors("empty_module", check, path=[modules])
