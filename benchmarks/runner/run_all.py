"""Measure every technique, each in a process of its own, and write down what came out.

    python benchmarks/runner/run_all.py --output benchmarks/results/mine
    python benchmarks/runner/run_all.py --only caching. vectors.normalize_batch --rounds 9

One JSON file per technique plus ``SUMMARY.md``. A run that was interrupted continues where it
stopped; ``--fresh`` starts over. The figures belong to the machine they were made on: compare
variants inside one file, not files of different machines. Leave the machine alone meanwhile.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

from velopt import catalog

RUNNER = Path(__file__).resolve().parent


def _measure(identity: str, target: Path, options: argparse.Namespace) -> str | None:
    """Run one benchmark. Returns what went wrong, or ``None``."""
    draft = target.with_suffix(".part")
    command = [sys.executable, "-m", "velopt", "bench", identity, "--output", str(draft)]
    command += ["--rounds", str(options.rounds)]
    command += ["--sizes", *options.sizes] if options.sizes else []
    command += ["--isolate"] if options.isolate else []
    try:
        done = subprocess.run(
            command,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=options.timeout,
            check=False,
        )
    except subprocess.TimeoutExpired:
        draft.unlink(missing_ok=True)
        return f"stopped after {options.timeout:g} s"
    if done.returncode != 0 or not draft.is_file():
        draft.unlink(missing_ok=True)
        lines = (done.stderr or done.stdout).strip().splitlines()
        return lines[-1] if lines else f"ended with {done.returncode}"
    (report,) = json.loads(draft.read_text(encoding="utf-8"))["reports"]
    target.write_text(json.dumps(report, indent=1) + "\n", encoding="utf-8", newline="\n")
    draft.unlink()
    return None


def main(argv: list[str] | None = None) -> int:
    reader = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    reader.add_argument("--output", type=Path, default=Path("benchmarks/results/local"))
    reader.add_argument("--only", nargs="+", metavar="ID", help="ids, or beginnings of ids")
    reader.add_argument("--rounds", type=int, default=5)
    reader.add_argument("--sizes", nargs="+")
    reader.add_argument(
        "--isolate", action="store_true", help="also peak memory of fresh processes"
    )
    reader.add_argument("--timeout", type=float, default=900, help="seconds for one technique")
    reader.add_argument("--pause", type=float, default=0.5, help="seconds between two techniques")
    reader.add_argument("--services", action="store_true", help="also what needs a server")
    reader.add_argument("--fresh", action="store_true", help="measure again what is already there")
    options = reader.parse_args(argv)
    chosen: list[Any] = []
    skipped: dict[str, str] = {}
    for entry in catalog.load():
        if options.only and not entry.id.startswith(tuple(options.only)):
            continue
        missing = catalog.missing_extras(entry)
        if missing:
            skipped[entry.id] = f"needs {', '.join(missing)}"
        elif entry.services and not options.services:
            skipped[entry.id] = f"needs {', '.join(entry.services)}"
        elif entry.is_experiment and catalog.checkout_root() is None:
            skipped[entry.id] = "an experiment: runs from a checkout"
        else:
            chosen.append(entry)
    options.output.mkdir(parents=True, exist_ok=True)
    failed: dict[str, str] = {}
    for number, entry in enumerate(chosen, 1):
        target = options.output / f"{entry.id}.json"
        if target.is_file() and not options.fresh:
            continue
        started = time.monotonic()
        problem = _measure(entry.id, target, options)
        taken = time.monotonic() - started
        print(f"[{number}/{len(chosen)}] {entry.id}: {problem or 'ok'} ({taken:.0f} s)", flush=True)
        if problem:
            failed[entry.id] = problem
        time.sleep(options.pause)
    notes = options.output / "not_measured.json"
    left_out = {**skipped, **failed}
    if left_out:
        notes.write_text(json.dumps(left_out, indent=1) + "\n", encoding="utf-8", newline="\n")
    else:
        notes.unlink(missing_ok=True)
    subprocess.run([sys.executable, RUNNER / "summary.py", options.output], check=True)
    print(f"{len(chosen) - len(failed)} measured, {len(failed)} failed, {len(skipped)} left out")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
