"""``python -m velopt``: find a technique, see it work, measure it, copy it, check them all."""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence
from importlib.util import find_spec
from pathlib import Path

from velopt import __version__, catalog


def _table(rows: Sequence[Sequence[str]]) -> str:
    widths = [max(len(row[i]) for row in rows) for i in range(len(rows[0]))]
    return "\n".join(
        "  ".join(cell.ljust(width) for cell, width in zip(row, widths, strict=True)).rstrip()
        for row in rows
    )


def _list(options: argparse.Namespace) -> int:
    word = (options.search or "").casefold()
    chosen = [
        entry
        for entry in catalog.load()
        if (not options.domain or entry.domain == options.domain)
        and (options.experiments or not entry.is_experiment)
        and word in f"{entry.id} {entry.title} {entry.problem} {' '.join(entry.tags)}".casefold()
    ]
    if options.json:
        print(json.dumps([entry.__dict__ for entry in chosen], indent=2, ensure_ascii=False))
        return 0
    if not chosen:
        print("nothing matches", file=sys.stderr)
        return 1
    rows = [("id", "status", "needs", "problem it solves")]
    for entry in chosen:
        needs = ", ".join((*entry.requires, *entry.services)) or "-"
        rows.append((entry.id, entry.status, needs, entry.problem))
    print(_table(rows))
    return 0


def _info(options: argparse.Namespace) -> int:
    entry = catalog.find(options.technique)
    if options.json:
        print(json.dumps(entry.__dict__, indent=2, ensure_ascii=False))
        return 0
    if entry.is_experiment:
        catalog.load_part(entry, "benchmark")
    spec = find_spec(entry.module)
    if spec is None or spec.origin is None:
        raise catalog.NotHere(f"{entry.module} is not installed here")
    print(Path(spec.origin).with_name("README.md").read_text(encoding="utf-8"))
    return 0


def _refuse_missing(entry: catalog.Technique) -> bool:
    missing = catalog.missing_extras(entry)
    if missing:
        print(f"{entry.id} needs: {', '.join(missing)}", file=sys.stderr)
        print("install with: pip install 'velopt[all]'", file=sys.stderr)
    return bool(missing)


def _demo(options: argparse.Namespace) -> int:
    entry = catalog.find(options.technique)
    if _refuse_missing(entry):
        return 2
    catalog.load_part(entry, "example").main()
    return 0


def _bench(options: argparse.Namespace) -> int:
    from velopt.bench.runner import CannotRunHere, render, run_suite

    if bool(options.technique) == options.all:
        print("give one technique, or --all", file=sys.stderr)
        return 2
    entries = catalog.load() if options.all else [catalog.find(options.technique)]
    if options.all:
        entries = [entry for entry in entries if not entry.services]
    reports, failed = [], 0
    for entry in entries:
        if catalog.missing_extras(entry):
            failed += not options.all
            _refuse_missing(entry)
            continue
        suite = catalog.load_suite(entry.id)
        sizes = list(suite.datasets)[:1] if options.quick else list(suite.datasets)
        if options.sizes:
            sizes = [size for size in options.sizes if size in suite.datasets]
            if len(sizes) < len(options.sizes) and not options.all:
                print(f"{entry.id} has the sizes {', '.join(suite.datasets)}", file=sys.stderr)
                return 2
            if not sizes:
                continue
        try:
            report = run_suite(
                suite,
                sizes=sizes,
                rounds=options.rounds or (2 if options.quick else 5),
                sample_seconds=0.02 if options.quick else 0.1,
                memory=not options.no_memory,
                isolate=options.isolate,
            )
        except CannotRunHere as error:
            print(error, file=sys.stderr)
            if not options.all:
                return 2
            continue
        except Exception as error:
            if not options.all:
                raise
            print(f"{entry.id}: {type(error).__name__}: {error}", file=sys.stderr)
            failed += 1
            continue
        reports.append(report)
        print(render(report), end="\n\n", flush=True)
    if options.output:
        payload = {"reports": [report.as_dict() for report in reports]}
        Path(options.output).write_text(json.dumps(payload, indent=1) + "\n", encoding="utf-8")
    return 1 if failed else 0


def _copy(options: argparse.Namespace) -> int:
    from velopt.copying import copy_technique

    for path in copy_technique(options.technique, Path(options.destination), force=options.force):
        print(path)
    return 0


def _check(options: argparse.Namespace) -> int:
    from velopt.check import check_all

    problems = check_all(run_examples=not options.no_examples, only=options.technique)
    for problem in problems:
        print(problem, file=sys.stderr)
    count = 1 if options.technique else len(catalog.load())
    native = "present" if find_spec("velopt._native") else "not installed (pure Python is used)"
    print(f"{count} checked, {len(problems)} problem{'' if len(problems) == 1 else 's'}")
    print(f"compiled extension: {native}")
    return 1 if problems else 0


def parser() -> argparse.ArgumentParser:
    root = argparse.ArgumentParser(prog="velopt", description=__doc__)
    root.add_argument("--version", action="version", version=f"velopt {__version__}")
    commands = root.add_subparsers(dest="command", required=True)

    listing = commands.add_parser("list", help="show the techniques")
    listing.add_argument("--domain", choices=catalog.DOMAINS)
    listing.add_argument("--search", metavar="WORD", help="only entries that mention WORD")
    listing.add_argument("--experiments", action="store_true", help="also what was not recommended")
    listing.add_argument("--json", action="store_true")
    listing.set_defaults(run=_list)

    info = commands.add_parser("info", help="explain one technique")
    info.add_argument("technique")
    info.add_argument("--json", action="store_true", help="its catalog entry only")
    info.set_defaults(run=_info)

    demo = commands.add_parser("demo", help="run a technique's example")
    demo.add_argument("technique")
    demo.set_defaults(run=_demo)

    bench = commands.add_parser("bench", help="compare the results, then measure")
    bench.add_argument("technique", nargs="?")
    bench.add_argument("--all", action="store_true", help="every technique that needs no service")
    bench.add_argument("--quick", action="store_true", help="smallest data set, few repeats")
    bench.add_argument("--sizes", nargs="+", metavar="SIZE")
    bench.add_argument("--rounds", type=int)
    bench.add_argument("--no-memory", action="store_true")
    bench.add_argument("--isolate", action="store_true", help="peak memory in fresh processes")
    bench.add_argument("--output", metavar="FILE", help="also write the figures as JSON")
    bench.set_defaults(run=_bench)

    copy = commands.add_parser("copy", help="copy one technique's code into your project")
    copy.add_argument("technique")
    copy.add_argument("destination")
    copy.add_argument("--force", action="store_true", help="overwrite existing files")
    copy.set_defaults(run=_copy)

    check = commands.add_parser("check", help="check the catalog against the code")
    check.add_argument("technique", nargs="?")
    check.add_argument("--no-examples", action="store_true", help="do not run the examples")
    check.set_defaults(run=_check)
    return root


def main(argv: Sequence[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        # A Windows console may not know every character an example prints.
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace")
    options = parser().parse_args(argv)
    try:
        return int(options.run(options))
    except (KeyError, catalog.NotHere, FileExistsError) as error:
        print(error.args[0], file=sys.stderr)
        return 2
