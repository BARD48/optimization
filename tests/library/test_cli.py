"""The command line as a user sees it."""

import json
import subprocess
import sys

import pytest

import velopt
from velopt import catalog
from velopt.cli import main

KNOWN = "imaging.direct_png"


def test_module_and_version():
    done = subprocess.run(
        [sys.executable, "-m", "velopt", "--version"], capture_output=True, text=True, timeout=60
    )
    assert done.returncode == 0
    assert done.stdout.strip() == f"velopt {velopt.__version__}"


def test_list_filters_and_prints_json(capsys):
    assert main(["list", "--domain", "imaging", "--search", "PNG", "--json"]) == 0
    entries = json.loads(capsys.readouterr().out)
    assert KNOWN in [entry["id"] for entry in entries]
    assert all(entry["id"].startswith("imaging.") for entry in entries)


def test_list_hides_experiments_until_asked(capsys):
    assert main(["list"]) == 0
    assert " experiment " not in capsys.readouterr().out


def test_list_says_when_nothing_matches(capsys):
    assert main(["list", "--search", "zzz-no-such-word"]) == 1
    assert "nothing matches" in capsys.readouterr().err


def test_info_shows_the_readme_or_the_entry(capsys):
    assert main(["info", KNOWN]) == 0
    assert "## Trade-offs" in capsys.readouterr().out
    assert main(["info", KNOWN, "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["id"] == KNOWN


@pytest.mark.parametrize("command", ["info", "demo", "bench", "check"])
def test_an_unknown_technique_is_a_clear_error(command, capsys):
    assert main([command, "imaging.nothing"]) == 2
    assert "there is no technique" in capsys.readouterr().err


def test_bench_writes_its_report(tmp_path, capsys):
    pytest.importorskip("PIL")
    target = tmp_path / "report.json"
    assert main(["bench", KNOWN, "--quick", "--rounds", "1", "--output", str(target)]) == 0
    assert "reference:" in capsys.readouterr().out
    (report,) = json.loads(target.read_text("utf-8"))["reports"]
    assert report["technique"] == KNOWN
    assert {"python", "system", "logical_cpus"} <= set(report["environment"])
    assert not {"node", "host", "user", "path"} & set(report["environment"])


def test_bench_names_the_sizes_when_asked_for_another(capsys):
    assert main(["bench", "imaging.direct_png", "--sizes", "enormous"]) == 2
    assert "imaging.direct_png has the sizes small" in capsys.readouterr().err


def test_bench_says_what_is_missing(monkeypatch, capsys):
    monkeypatch.delenv("VELOPT_TEST_DSN", raising=False)
    if catalog.missing_extras(catalog.find("database.lock_session")):
        pytest.skip("needs the database extra")
    assert main(["bench", "database.lock_session", "--quick"]) == 2
    assert "the reference cannot run: no PostgreSQL server" in capsys.readouterr().err


def test_bench_needs_one_technique_or_all(capsys):
    assert main(["bench"]) == 2
    assert main(["bench", KNOWN, "--all"]) == 2
    assert "one technique" in capsys.readouterr().err


def test_copy_gives_a_file_that_works_alone(tmp_path, capsys):
    pytest.importorskip("PIL")
    assert main(["copy", KNOWN, str(tmp_path / "mine")]) == 0
    copied = tmp_path / "mine" / "direct_png.py"
    assert str(copied) in capsys.readouterr().out
    code = (
        "import sys; sys.path.insert(0, sys.argv[1]); import direct_png;"
        "assert direct_png.encode_png(bytes(3), 1, 1)[:4] == b'\\x89PNG';"
        "print(any(m.split('.')[0] == 'velopt' for m in sys.modules))"
    )
    done = subprocess.run(
        [sys.executable, "-c", code, str(tmp_path / "mine")],
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert (done.returncode, done.stdout.strip()) == (0, "False"), done.stderr


def test_copy_does_not_overwrite_unless_told(tmp_path, capsys):
    assert main(["copy", KNOWN, str(tmp_path)]) == 0
    (tmp_path / "direct_png.py").write_text("mine", encoding="utf-8")
    assert main(["copy", KNOWN, str(tmp_path)]) == 2
    assert "--force" in capsys.readouterr().err
    assert (tmp_path / "direct_png.py").read_text("utf-8") == "mine"
    assert main(["copy", KNOWN, str(tmp_path), "--force"]) == 0
    assert "MIT License" in (tmp_path / "direct_png.py").read_text("utf-8")


def test_check_of_one_technique(capsys):
    assert main(["check", KNOWN]) == 0
    assert "0 problems" in capsys.readouterr().out
