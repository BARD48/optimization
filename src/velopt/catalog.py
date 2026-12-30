"""Reads ``catalog.toml``, the one place where a technique is registered."""

from __future__ import annotations

import importlib
import importlib.util
import tomllib
from collections.abc import Iterator
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from types import ModuleType
from typing import Any

from velopt.bench.suite import Suite

#: ``stable``: use it. ``experiment``: runs and is measured, but did not earn a recommendation.
STATUSES = ("stable", "experiment")

DOMAINS = (
    "memory",
    "caching",
    "indexing",
    "serialization",
    "vectors",
    "native",
    "imaging",
    "documents",
    "concurrency",
    "database",
    "reliability",
    "io",
    "measurement",
)


@dataclass(frozen=True)
class Technique:
    """One entry of the catalog."""

    id: str
    title: str
    problem: str
    status: str
    use_when: str
    avoid_when: str
    limits: str
    module: str
    reference: str
    solution: str
    example: str
    benchmark: str
    tests: str
    requires: tuple[str, ...] = ()
    services: tuple[str, ...] = ()
    outcome: str = ""
    tags: tuple[str, ...] = field(default=())

    @property
    def domain(self) -> str:
        return self.id.split(".", 1)[0]

    @property
    def name(self) -> str:
        return self.id.split(".", 1)[1]

    @property
    def is_experiment(self) -> bool:
        return self.status == "experiment"


class CatalogError(ValueError):
    """The catalog does not say what it must."""


class NotHere(RuntimeError):
    """The technique exists, but this installation does not carry it."""


def checkout_root() -> Path | None:
    """The repository this package runs from, or ``None`` when it was installed as a wheel."""
    root = Path(__file__).resolve().parents[2]
    return root if (root / "catalog.toml").is_file() and (root / "src").is_dir() else None


def catalog_path() -> Path:
    root = checkout_root()
    return root / "catalog.toml" if root else Path(__file__).with_name("catalog.toml")


def _entry(raw: dict[str, Any], status: str) -> Technique:
    identity = raw.get("id", "?")
    domain, dot, name = str(identity).partition(".")
    if not dot or domain not in DOMAINS or not name.isidentifier():
        raise CatalogError(f"{identity}: an id is '<domain>.<name>'")
    package = f"experiments.{identity}" if status == "experiment" else f"velopt.{identity}"
    folder = f"tests/experiments/{domain}/{name}" if status == "experiment" else None
    known = {
        "module": package,
        "reference": f"{package}.baseline",
        "solution": f"{package}.optimized",
        "example": f"{package}.example",
        "benchmark": f"{package}.benchmark",
        "tests": folder or f"tests/{domain}/{name}",
        "status": status,
    }
    values = {**known, **raw}
    for key in ("requires", "services", "tags"):
        values[key] = tuple(values.get(key, ()))
    try:
        return Technique(**values)
    except TypeError as error:
        raise CatalogError(f"{identity}: {error}") from None


def parse(text: str) -> tuple[Technique, ...]:
    """Read a catalog. Raises :class:`CatalogError` on a missing, unknown or repeated entry."""
    raw = tomllib.loads(text)
    entries = [_entry(item, item.get("status", "stable")) for item in raw.get("technique", ())]
    seen: set[str] = set()
    for entry in entries:
        if entry.status not in STATUSES:
            raise CatalogError(f"{entry.id}: status must be one of {', '.join(STATUSES)}")
        if entry.id in seen:
            raise CatalogError(f"{entry.id}: registered twice")
        if entry.is_experiment and not entry.outcome:
            raise CatalogError(f"{entry.id}: an experiment says what came out of it")
        seen.add(entry.id)
    return tuple(sorted(entries, key=lambda e: (DOMAINS.index(e.domain), e.is_experiment, e.name)))


@lru_cache(maxsize=1)
def load() -> tuple[Technique, ...]:
    return parse(catalog_path().read_text(encoding="utf-8"))


def find(identity: str) -> Technique:
    for entry in load():
        if entry.id == identity:
            return entry
    raise KeyError(f"there is no technique {identity!r}; see: python -m velopt list")


def load_part(entry: Technique, part: str) -> ModuleType:
    """Import ``baseline``, ``optimized``, ``example`` or ``benchmark`` of a technique.

    Experiments are not part of the installed package; they run from a checkout.
    """
    name = f"{entry.module}.{part}"
    root = checkout_root()
    if entry.is_experiment and root is None:
        raise NotHere(f"{entry.id} is an experiment: run it from a checkout of the repository")
    if entry.is_experiment and root is not None and importlib.util.find_spec("experiments") is None:
        import sys

        sys.path.append(str(root))
        importlib.invalidate_caches()
    return importlib.import_module(name)


def load_suite(identity: str) -> Suite:
    suite = load_part(find(identity), "benchmark").SUITE
    if not isinstance(suite, Suite):
        raise CatalogError(f"{identity}: benchmark.SUITE is not a Suite")
    return suite


def missing_extras(entry: Technique) -> list[str]:
    """Import names an entry requires that are not installed here."""
    return [name for name in entry.requires if importlib.util.find_spec(name) is None]


def by_domain() -> Iterator[tuple[str, list[Technique]]]:
    entries = load()
    for domain in DOMAINS:
        members = [entry for entry in entries if entry.domain == domain]
        if members:
            yield domain, members
