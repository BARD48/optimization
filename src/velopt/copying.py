"""Copies one technique out of the package, so that a project can own the code it needs."""

from __future__ import annotations

from importlib.util import find_spec
from pathlib import Path

from velopt import catalog


def copy_technique(identity: str, destination: Path, *, force: bool = False) -> list[Path]:
    """Write ``<destination>/<name>.py``: the solution alone, which imports nothing from velopt."""
    entry = catalog.find(identity)
    if entry.is_experiment:
        raise KeyError(f"{identity} is an experiment and not offered for use")
    spec = find_spec(entry.solution)
    if spec is None or spec.origin is None:
        raise KeyError(f"{identity}: its code is not here")
    source = Path(spec.origin).read_text(encoding="utf-8")
    target = destination / f"{entry.name}.py"
    if target.exists() and not force:
        raise FileExistsError(f"{target} exists; use --force to overwrite it")
    destination.mkdir(parents=True, exist_ok=True)
    header = f"# From velopt ({entry.id}), MIT License. Tests and benchmark: see that package.\n"
    target.write_text(header + source, encoding="utf-8", newline="\n")
    return [target]
