"""Try one suite straight from its module, before it is registered in the catalog.

``python -m velopt.bench.try_suite <domain>.<name> [size ...]``
"""

from __future__ import annotations

import importlib
import sys
from pathlib import Path

from velopt.bench.runner import render, run_suite


def main(argv: list[str]) -> int:
    if not argv:
        print(__doc__, file=sys.stderr)
        return 2
    identity, *sizes = argv
    sys.path.insert(0, str(Path.cwd()))
    for package in ("velopt", "experiments"):
        try:
            suite = importlib.import_module(f"{package}.{identity}.benchmark").SUITE
            break
        except ModuleNotFoundError as error:
            if error.name is None or not f"{package}.{identity}.benchmark".startswith(error.name):
                raise
    else:
        print(f"no benchmark module for {identity}", file=sys.stderr)
        return 2
    chosen = sizes or list(suite.datasets)[:1]
    reference = suite.variants[0]
    if reference.unavailable is not None and (reason := reference.unavailable()):
        print(f"{identity} cannot run here: {reason}", file=sys.stderr)
        return 2
    print(render(run_suite(suite, sizes=chosen, rounds=2, sample_seconds=0.02)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
