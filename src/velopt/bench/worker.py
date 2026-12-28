"""One variant in a process of its own, for the runner's ``--isolate``."""

from __future__ import annotations

import json
import sys

from velopt.bench.runner import peak_of_this_process
from velopt.catalog import load_suite


def main(argv: list[str]) -> int:
    technique, name, size, run = argv
    suite = load_suite(technique)
    variant = {v.name: v for v in suite.variants}[name]
    data = suite.datasets[size]()
    prepared = variant.setup(data) if variant.setup else data
    try:
        if run == "yes":
            variant.run(prepared)
    finally:
        if variant.teardown:
            variant.teardown(prepared)
    print(json.dumps({"peak_rss": peak_of_this_process()}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
