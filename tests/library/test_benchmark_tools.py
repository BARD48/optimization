"""Synthetic data is the same everywhere, and the long runner writes, resumes and reports."""

import importlib.util
import json
from pathlib import Path

import pytest

ENVIRONMENT = ("implementation", "python", "system", "release", "machine", "logical_cpus")
BENCHMARKS = Path(__file__).resolve().parents[2] / "benchmarks"


def _load(folder, name):
    spec = importlib.util.spec_from_file_location(
        f"bench_{name}", BENCHMARKS / folder / f"{name}.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_the_data_sets_match_their_checksums(capsys):
    assert _load("datasets", "export").main(["--check"]) == 0, capsys.readouterr().out


def test_the_data_sets_can_be_written(tmp_path, capsys):
    assert _load("datasets", "export").main([str(tmp_path / "out")]) == 0
    answer = json.loads((tmp_path / "out" / "vector-answer-64x256.json").read_bytes())
    assert sorted(item["index"] for item in answer["items"]) == list(range(64))
    assert "bytes" in capsys.readouterr().out


def test_a_run_writes_one_file_each_and_resumes(tmp_path, capsys):
    pytest.importorskip("PIL")
    runner = _load("runner", "run_all")
    arguments = ["--output", str(tmp_path), "--only", "imaging.direct_png", "--rounds", "1"]
    arguments += ["--sizes", "small", "--pause", "0"]
    assert runner.main(arguments) == 0
    written = tmp_path / "imaging.direct_png.json"
    first = written.read_bytes()
    summary = (tmp_path / "SUMMARY.md").read_text("utf-8")
    assert "| `imaging.direct_png` | small |" in summary
    assert "reference" in summary
    capsys.readouterr()
    assert runner.main(arguments) == 0
    assert "imaging.direct_png: ok" not in capsys.readouterr().out  # nothing was measured again
    assert written.read_bytes() == first


def test_a_failure_is_written_down_and_not_hidden(tmp_path, capsys):
    pytest.importorskip("PIL")
    runner = _load("runner", "run_all")
    arguments = ["--output", str(tmp_path), "--only", "imaging.direct_png", "--sizes", "huge"]
    (tmp_path / "other.json").write_text(
        json.dumps(
            {
                "technique": "memory.other",
                "reference": "a",
                "environment": dict.fromkeys(ENVIRONMENT, "x"),
                "settings": {"rounds": 1},
                "time_is_secondary": True,
                "results": [
                    {
                        "variant": name,
                        "size": "small",
                        "skipped": None,
                        "wall_median_s": 0.5,
                        "cpu_s": None,
                        "python_peak_bytes": None,
                        "process_peak_bytes": 3072 if name == "a" else None,
                        "observed": {"calls": 3},
                    }
                    for name in "ab"
                ],
            }
        ),
        encoding="utf-8",
    )
    assert runner.main([*arguments, "--pause", "0"]) == 1
    assert "has the sizes" in (tmp_path / "not_measured.json").read_text("utf-8")
    summary = (tmp_path / "SUMMARY.md").read_text("utf-8")
    assert "## Not measured here" in summary
    assert "| 500 ms | reference | - | - | 3.0 KiB | calls 3 |" in summary
    assert "| 500 ms | 1.00 (see facts) | - | - | - | calls 3 |" in summary  # unknown is a dash
