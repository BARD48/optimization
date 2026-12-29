"""Load and rest in turns, break in the middle, look at the file, and finish the run.

``python -m velopt.measurement.soak_runner.example --minutes 5`` runs longer.
"""

from __future__ import annotations

import argparse
import tempfile
from pathlib import Path

from velopt.measurement.process_memory import process_memory
from velopt.measurement.soak_runner import SoakPhase, read_soak, run_soak


def main(minutes: float = 0.01) -> None:
    kept: list[bytes] = []
    broken = False

    def step() -> None:
        nonlocal broken
        kept.append(bytes(100))
        sum(range(5_000))
        if len(kept) == 200 and not broken:
            broken = True
            raise ConnectionError("the service went away")

    def sample() -> dict[str, float | None]:
        return {"kept": len(kept), "memory": process_memory().rss}

    part = minutes * 60 / 4
    phases = [
        SoakPhase("load", part, step),
        SoakPhase("rest", part),
        SoakPhase("load again", part, step),
        SoakPhase("rest again", part),
    ]
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "soak.jsonl"
        try:
            run_soak(phases, sample, path, every=part / 5)
        except ConnectionError as error:
            print(f"the run broke: {error}")
        left = read_soak(path)
        print(f"on disk: {left.outcome}, {len(left.samples)} samples, {left.steps} steps")
        done = run_soak(phases, sample, path, every=part / 5, resume=True)
        print(f"after going on: {done.outcome}, {len(done.samples)} samples, {done.steps} steps")
        for name in ("rest", "rest again"):
            seen = done.series("kept", phase=name)
            # A step that takes longer than a whole phase leaves that phase without a sample.
            print(f"  kept while in '{name}':", seen[-1][1] if seen else "no sample")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--minutes", type=float, default=0.01)
    main(parser.parse_args().minutes)
