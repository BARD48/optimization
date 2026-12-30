import json
import random
import subprocess
import sys

import pytest

from velopt.measurement.affected_tests import (
    ImportGraph,
    SelectionRule,
    affected_tests,
    build_import_graph,
    python_sources,
)
from velopt.measurement.affected_tests.baseline import all_tests
from velopt.measurement.affected_tests.benchmark import (
    _all,
    _selected,
    make_project,
    misses_nothing,
)
from velopt.measurement.affected_tests.example import main

MODULES = ["a.py", "p/__init__.py", "p/b.py", "p/c.py", "p/q/__init__.py", "p/q/d.py", "n/e.py"]


def dotted(path):
    return path.removesuffix(".py").removesuffix("/__init__").replace("/", ".")


def statement(importer, target, style):
    """One way to write that ``importer`` loads ``target``."""
    name = dotted(target)
    parent, _, last = name.rpartition(".")
    here = importer.split("/")[:-1]
    there = name.split(".")
    if style == 0 and parent:
        return f"from {parent} import {last}"
    if style == 1:
        return f"def f():\n    import {name}"
    if style == 2 and here and there[: len(here)] == here and len(there) > len(here):
        rest = there[len(here) :]
        return f"from .{'.'.join(rest[:-1])} import {rest[-1]}"
    if style == 3:
        return f"import importlib\nimportlib.import_module({name!r})"
    if style == 4:
        return f"from typing import TYPE_CHECKING\nif TYPE_CHECKING:\n    from {name} import x"
    return f"import {name}"


def random_project(seed):
    """Sources, and for every file what it loads directly, known without reading the sources."""
    draw = random.Random(seed)
    sources, direct = {}, {}
    tests = ["tests/test_one.py", "tests/sub/test_two.py", "tests/sub/test_three.py"]
    conftests = ["tests/sub/conftest.py"] if draw.random() < 0.5 else []
    for path in [*MODULES, *tests, *conftests]:
        targets = [m for m in MODULES if m != path and draw.random() < 0.18]
        lines = [statement(path, m, draw.randrange(6)) for m in targets]
        sources[path] = "\n".join(lines) + "\n"
        direct[path] = set(targets)
    for path in direct:
        for loaded in {*direct[path], path}:
            for init in ("p/__init__.py", "p/q/__init__.py"):
                if loaded.startswith(init.removesuffix("__init__.py")) and path != init:
                    direct[path].add(init)
        if path in tests and path.startswith("tests/sub/"):
            direct[path].update(conftests)
    return sources, direct


def closure(direct, start):
    found = {start}
    while True:
        more = {used for user in found for used in direct[user]} - found
        if not more:
            return found
        found |= more


@pytest.mark.parametrize("seed", range(60))
def test_random_projects_select_what_the_model_says(seed):
    sources, direct = random_project(seed)
    graph = build_import_graph(sources)
    assert graph.unknown == {}
    draw = random.Random(seed + 1000)
    for changed in draw.sample(list(sources), 4):
        expected = {t for t in all_tests(sources) if changed in closure(direct, t)}
        found = affected_tests([changed], graph)
        assert set(found.tests) == expected, changed
        assert set(found.reasons) == expected and not found.everything


def test_the_graph_holds_all_that_the_interpreter_loads(tmp_path):
    projects = [random_project(seed)[0] for seed in range(3)]
    loaded_by = []
    script = (
        "import json, sys, importlib\n"
        "sys.path.insert(0, sys.argv[1])\n"
        "out = {}\n"
        "for name in sys.argv[2:]:\n"
        "    for m in list(sys.modules):\n"
        "        if m.split('.')[0] in ('a', 'p', 'n', 'tests'): del sys.modules[m]\n"
        "    try:\n"
        "        importlib.import_module(name)\n"
        "    except ImportError:\n"
        "        continue\n"
        "    out[name] = [m.__file__ for k, m in sys.modules.items()\n"
        "                 if k.split('.')[0] in ('a', 'p', 'n') and getattr(m, '__file__', None)]\n"
        "print(json.dumps(out))\n"
    )
    for number, sources in enumerate(projects):
        root = tmp_path / str(number)
        for path, text in sources.items():
            (root / path).parent.mkdir(parents=True, exist_ok=True)
            # Importing a name that the module does not have would end the import early.
            (root / path).write_text(text.replace(" import x", " import *"))
        paths = [p for p in sources if not p.endswith("conftest.py")]
        ran = subprocess.run(
            [sys.executable, "-I", "-B", "-c", script, str(root), *map(dotted, paths)],
            capture_output=True,
            text=True,
            timeout=60,
            check=True,
        )
        graph = build_import_graph(python_sources(root))
        for name, files in json.loads(ran.stdout).items():
            start = next(p for p in paths if dotted(p) == name)
            real = {f.replace("\\", "/").split(f"/{number}/", 1)[1] for f in files}
            missing = real - closure({k: set(v) for k, v in graph.imports.items()}, start)
            assert not missing, (number, start, missing)
            loaded_by.append(len(real))
    assert sum(loaded_by) > 20


def select(sources, changed, **options):
    return affected_tests(changed, build_import_graph(sources), **options)


BASE = {
    "src/app/__init__.py": "",
    "src/app/core.py": "",
    "src/app/extra.py": "",
    "tests/test_core.py": "from app import core",
    "tests/test_other.py": "import json",
}


def test_source_roots_and_attributes_of_a_package():
    assert select(BASE, ["src\\app\\core.py"]).tests == ("tests/test_core.py",)
    facade = dict(BASE, **{"src/app/__init__.py": "from .extra import thing"})
    facade["tests/test_core.py"] = "from app import thing"
    assert select(facade, ["src/app/extra.py"]).tests == ("tests/test_core.py",)


def test_star_imports_siblings_and_named_strings():
    sources = dict(BASE)
    sources["tests/test_core.py"] = "from app import *"
    assert select(sources, ["src/app/extra.py"]).tests == ("tests/test_core.py",)
    for text in (
        "def t(mocker):\n    mocker.patch('app.core.value', 1)",
        "def t(monkeypatch):\n    monkeypatch.setattr('app.core.value', 1)",
        "import pytest\npytest.importorskip('app.core')",
        "pytest_plugins = ['app.core']",
        "pytest_plugins: list[str] = ['app.core']",
        "pytest_plugins = []\npytest_plugins += ['app.core']",
        "import runpy\nrunpy.run_module('app.core')",
        "from importlib import import_module as load\nload('app.core')",
    ):
        sources["tests/test_core.py"] = text
        assert select(sources, ["src/app/core.py"]).tests == ("tests/test_core.py",), text
    sources["tests/helpers.py"] = ""
    sources["tests/test_core.py"] = "import helpers"
    assert select(sources, ["tests/helpers.py"]).tests == ("tests/test_core.py",)


@pytest.mark.parametrize(
    "text",
    [
        "import importlib\nimportlib.import_module(name)",
        "__import__('app.' + name)",
        "from importlib import import_module\nload = import_module",
        "import importlib\nimportlib.import_module('.x', package)",
        "exec(code)",
        "import sys\nsys.path.append('tools')",
        "from sys import path as places\nplaces.append('tools')",
        "pytest_plugins: list[str] = plugins()",
        "import pkgutil\nlist(pkgutil.iter_modules())",
        "def broken(:",
    ],
)
def test_what_cannot_be_told_is_always_selected_with_its_users(text):
    sources = dict(BASE, **{"src/app/dynamic.py": text})
    sources["tests/test_dynamic.py"] = "import app.dynamic"
    found = select(sources, ["src/app/core.py"])
    assert found.tests == ("tests/test_core.py", "tests/test_dynamic.py")
    assert found.reasons["tests/test_dynamic.py"].startswith("always: src/app/dynamic.py has ")


def test_a_method_called_eval_is_not_the_builtin():
    assert build_import_graph({"a.py": "model.eval()"}).unknown == {}


def test_conftest_applies_to_its_folder_and_below():
    sources = dict(BASE)
    sources["tests/api/conftest.py"] = "import app.extra"
    sources["tests/api/deep/test_x.py"] = ""
    assert select(sources, ["src/app/extra.py"]).tests == ("tests/api/deep/test_x.py",)
    assert select(sources, ["tests/api/conftest.py"]).tests == ("tests/api/deep/test_x.py",)


def test_deleted_and_renamed_files_need_the_graph_from_before():
    old = build_import_graph(BASE)
    new_sources = dict(BASE)
    new_sources["src/app/kernel.py"] = new_sources.pop("src/app/core.py")
    new = build_import_graph(new_sources)
    changed = ["src/app/core.py", "src/app/kernel.py"]
    for names in (changed, []):
        found = affected_tests(names, new, before=old)
        assert found.tests == ("tests/test_core.py",) and not found.everything
    lost = affected_tests(changed, new)
    assert lost.everything and "src/app/core.py" in lost.why
    stored = ImportGraph(*json.loads(json.dumps([old.imports, old.unknown])))
    assert affected_tests(changed, new, before=stored).tests == ("tests/test_core.py",)


def test_other_files_follow_the_rules_and_otherwise_select_everything():
    graph = build_import_graph(BASE)
    every = ("tests/test_core.py", "tests/test_other.py")
    for changed in (["uv.lock"], None, ["scripts/tool.py"]):
        found = affected_tests(changed, graph)
        assert found.everything and found.tests == every
        assert set(found.reasons.values()) == {found.why}
    rules = [SelectionRule("*.md"), SelectionRule("*.json", ("tests/test_core*",))]
    assert affected_tests(["docs/a.md"], graph, rules=rules).tests == ()
    found = affected_tests(["data/x.json"], graph, rules=rules)
    assert found.reasons == {"tests/test_core.py": "rule '*.json' for data/x.json"}
    wrong = affected_tests(["x.json"], graph, rules=[SelectionRule("*.json", ("tests/gone.py",))])
    assert wrong.everything and "names no test" in wrong.why
    kept = affected_tests([], graph, always=["*other*"])
    assert kept.tests == ("tests/test_other.py",)


def test_reasons_name_the_way():
    sources = dict(BASE, **{"src/app/core.py": "from . import extra"})
    found = select(sources, ["src/app/extra.py"])
    assert found.reasons == {"tests/test_core.py": "imports src/app/core.py -> src/app/extra.py"}


def test_read_sources_leaves_out_environments(tmp_path):
    for path in (
        "a.py",
        "pkg/b.py",
        ".hidden/c.py",
        "env/pyvenv.cfg",
        "env/d.py",
        "e.txt",
        "build/f.py",
        "pkg/build/g.py",
    ):
        (tmp_path / path).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / path).write_text("")
    assert sorted(python_sources(tmp_path)) == ["a.py", "pkg/b.py", "pkg/build/g.py"]
    with pytest.raises(NotADirectoryError):
        python_sources(tmp_path / "missing")


def test_benchmark_and_example(capsys):
    project = make_project(6)
    reference, result = _all(project), _selected(project)
    assert misses_nothing(reference, result)
    assert result.selected["hub"] == reference.selected["hub"]
    assert len(result.selected["top_layer"]) == 1
    main()
    assert "everything" not in capsys.readouterr().out.split("shop/money.py:")[0]
