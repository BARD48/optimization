import os
import py_compile
import shutil
from importlib.util import MAGIC_NUMBER, cache_from_source
from pathlib import Path

import pytest

from velopt.reliability.precompiled_start import baseline, compile_tree, stale_bytecode
from velopt.reliability.precompiled_start.benchmark import ship, start, write_package

MODULES = 4
ALL = MODULES + 1  # with the __init__


@pytest.fixture
def tree(tmp_path):
    write_package(tmp_path, MODULES, 3)
    return tmp_path


def bytecode(folder):
    return {file: (file.stat().st_mtime_ns, file.read_bytes()) for file in folder.rglob("*.pyc")}


def swap_value(tree, old, new):
    """Change a module without changing its size or time."""
    source = tree / "package" / "module_1.py"
    info = source.stat()
    text = source.read_text("utf-8")
    assert text.count(f"return {old}\n") == 1 and len(old) == len(new)
    source.write_text(text.replace(f"return {old}\n", f"return {new}\n"), "utf-8", newline="\n")
    os.utime(source, ns=(info.st_atime_ns, info.st_mtime_ns))


@pytest.mark.parametrize("checked", [True, False])
def test_a_start_after_the_build_compiles_nothing(tree, checked):
    report = compile_tree(tree, checked=checked)
    assert (report.compiled, report.unchanged, report.failed) == (ALL, 0, {})
    ship(tree)
    assert stale_bytecode(tree) == {}
    started = start(tree)
    assert (started.total, started.compiled) == (0 + 1 + 2 + 3, 0)


def test_the_usual_bytecode_is_useless_once_the_times_have_changed(tree):
    assert baseline.compile_tree(tree) and stale_bytecode(tree) == {}
    ship(tree)
    assert set(stale_bytecode(tree).values()) == {"times"} and len(stale_bytecode(tree)) == ALL
    assert start(tree).compiled == ALL
    # It is replaced, although it is there.
    assert compile_tree(tree).compiled == ALL and stale_bytecode(tree) == {}


def test_a_second_run_changes_nothing(tree, monkeypatch):
    compile_tree(tree)
    before = bytecode(tree)
    monkeypatch.setattr(py_compile, "compile", lambda *a, **k: pytest.fail("compiled again"))
    ship(tree)
    report = compile_tree(tree)  # works in a folder that cannot be written, too
    assert (report.compiled, report.unchanged, report.failed) == (0, ALL, {})
    assert bytecode(tree) == before


def test_only_what_has_changed_is_compiled_again(tree):
    compile_tree(tree)
    swap_value(tree, "1", "8")
    assert stale_bytecode(tree) == {tree / "package" / "module_1.py": "outdated"}
    report = compile_tree(tree)
    assert (report.compiled, report.unchanged) == (1, ALL - 1)
    assert stale_bytecode(tree) == {} and start(tree).total == 0 + 8 + 2 + 3


def test_checked_bytecode_is_never_run_when_it_is_stale(tree):
    compile_tree(tree)
    swap_value(tree, "1", "8")  # neither size nor time tell
    started = start(tree)
    assert (started.total, started.compiled) == (0 + 8 + 2 + 3, 1)


def test_unchecked_bytecode_is_run_even_when_it_is_stale(tree):
    """The documented risk, and the check that finds it."""
    compile_tree(tree, checked=False)
    swap_value(tree, "1", "8")
    started = start(tree)
    assert (started.total, started.compiled) == (0 + 1 + 2 + 3, 0)
    assert set(stale_bytecode(tree).values()) == {"outdated"}


def test_changing_the_mode_rewrites_the_files(tree):
    compile_tree(tree, checked=False)
    assert compile_tree(tree, checked=True).compiled == ALL
    swap_value(tree, "1", "8")
    assert start(tree).total == 0 + 8 + 2 + 3


def test_the_tree_can_move_after_the_build(tree, tmp_path_factory):
    compile_tree(tree)
    place = tmp_path_factory.mktemp("image") / "app"
    shutil.copytree(tree, place)
    shutil.rmtree(tree / "package")
    assert stale_bytecode(place) == {} and start(place).compiled == 0


def test_bytecode_of_another_version_does_not_count(tree):
    compile_tree(tree)
    first, second = tree / "package" / "module_0.py", tree / "package" / "module_1.py"
    own = Path(cache_from_source(first))
    own.rename(own.with_name("module_0.cpython-399.pyc"))
    other = Path(cache_from_source(second))
    other.write_bytes(bytes(4) + other.read_bytes()[4:])
    assert bytes(4) != MAGIC_NUMBER
    assert stale_bytecode(tree) == {first: "missing", second: "other version"}
    assert compile_tree(tree).compiled == 2 and stale_bytecode(tree) == {}


def test_a_cut_off_file_is_replaced(tree):
    compile_tree(tree)
    source = tree / "package" / "module_0.py"
    Path(cache_from_source(source)).write_bytes(MAGIC_NUMBER)
    assert stale_bytecode(tree) == {source: "missing"}
    assert compile_tree(tree).compiled == 1


def test_a_source_that_cannot_be_compiled_does_not_stop_the_others(tree):
    broken, odd = tree / "package" / "broken.py", tree / "package" / "odd.py"
    broken.write_text("def f(:\n")
    odd.write_bytes(b"x = '\xff'\n")
    report = compile_tree(tree)
    assert report.compiled == ALL and set(report.failed) == {broken, odd}
    assert "SyntaxError" in report.failed[broken]
    assert stale_bytecode(tree) == {broken: "missing", odd: "missing"}


def test_a_place_that_cannot_be_written_is_reported(tree):
    (tree / "package" / "__pycache__").write_text("a file where the folder should be")
    report = compile_tree(tree)
    assert report.compiled == 0 and len(report.failed) == ALL
    assert start(tree).compiled == ALL  # it still works, as slowly as before


def test_empty_and_missing_folders(tmp_path):
    report = compile_tree(tmp_path)
    assert (report.compiled, report.unchanged, stale_bytecode(tmp_path)) == (0, 0, {})
    (tmp_path / "__init__.py").write_bytes(b"")
    assert compile_tree(str(tmp_path)).compiled == 1
    for function in (compile_tree, stale_bytecode):
        with pytest.raises(FileNotFoundError):
            function(tmp_path / "missing")
