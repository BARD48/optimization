"""Check the order of the steps of an image recipe, and simulate its layer cache.

A builder keeps the result of every step and uses it again until the first step whose input has
changed; from there on, everything is done anew. So what changes with every commit belongs after
what is expensive: first the list of dependencies and their installation, then the sources, and
last the values that differ in each build. This module needs no builder and starts no container.

It reads a subset of the Dockerfile format, one stage only:

- ``FROM image``; ``ARG name`` and ``ARG name=value``; ``ENV name=value``; ``WORKDIR path``
- ``COPY source ... target``, where a source is a file, a folder or ``.``, without options or ``*``
- ``RUN command``
- ``CMD``, ``ENTRYPOINT``, ``EXPOSE``, ``LABEL``, ``USER``, ``VOLUME``, ``HEALTHCHECK`` and
  ``STOPSIGNAL``, which only describe the image
- comments, empty lines, and a ``\\`` at the end of a line that goes on in the next one
"""

from __future__ import annotations

import hashlib
import posixpath
import re
from collections.abc import Iterable, Iterator, Mapping
from dataclasses import dataclass, field
from fnmatch import fnmatchcase

_DESCRIBING = (
    "CMD", "ENTRYPOINT", "EXPOSE", "LABEL", "USER", "VOLUME", "HEALTHCHECK", "STOPSIGNAL",
)  # fmt: skip
#: Files that list dependencies. Only these should be copied before an installation.
MANIFESTS = (
    "requirements*.txt", "constraints*.txt", "pyproject.toml", "uv.lock", "poetry.lock",
    "environment.yml", "package.json", "package-lock.json", "yarn.lock", "pnpm-lock.yaml",
    "go.mod", "go.sum", "Cargo.toml", "Cargo.lock", "Gemfile", "Gemfile.lock", "composer.json",
    "composer.lock",
)  # fmt: skip
#: A command that fetches dependencies. The project's own ``pip install --no-deps .`` is none.
INSTALLS = re.compile(
    r"^(?!.*--no-deps\b).*"
    r"\b(pip3?|uv|poetry|conda|npm|pnpm|yarn|apt-get|apk|dnf|cargo|go|bundle|composer)\b"
    r"[^&|;]*\b(install|sync|ci|add|fetch|download)\b"
)
_VARIABLE = re.compile(r"\$(?:\{(\w+)\}|(\w+))")


class RecipeError(ValueError):
    """The recipe is outside of the supported subset, or does not fit the files or arguments."""


@dataclass(frozen=True)
class BuildStep:
    line: int  #: where it begins
    kind: str  #: ``COPY``, ``RUN``, ...
    text: str  #: everything after the kind
    sources: tuple[str, ...] = ()  #: of a ``COPY``; ``.`` is the whole context
    target: str = ""


@dataclass(frozen=True)
class LayerWarning:
    line: int
    reason: str


@dataclass(frozen=True)
class SourceChange:
    """What is new in a build: sizes of files (``None``: deleted) and build arguments."""

    files: Mapping[str, int | None] = field(default_factory=dict)
    args: Mapping[str, str] = field(default_factory=dict)


@dataclass(frozen=True)
class SimulatedBuild:
    rebuilt: tuple[int, ...]  #: lines of the steps that were done and not taken from the cache
    shipped_bytes: int  #: size of their layers, which everybody who uses the image has to fetch
    #: The image: path -> source file and its version, and every command that was run.
    content: Mapping[str, str]


def parse_recipe(recipe: str) -> list[BuildStep]:
    """The steps of a recipe. Raises :class:`RecipeError` with the line that is not understood."""
    steps = [_step(line, text) for line, text in _whole_lines(recipe)]
    kinds = [step.kind for step in steps]
    if kinds.count("FROM") != 1 or set(kinds[: kinds.index("FROM")]) - {"ARG"}:
        raise RecipeError("a recipe has exactly one FROM, and only ARG may come before it")
    return steps


def check_layers(
    recipe: str,
    *,
    per_build: Iterable[str] = (),
    manifests: Iterable[str] = MANIFESTS,
    installs: re.Pattern[str] = INSTALLS,
) -> list[LayerWarning]:
    """Steps that cause expensive ones after them to be done more often than necessary.

    A ``COPY`` before an installation may only copy files whose names match ``manifests``.
    ``per_build`` names arguments and variables that differ in every build, such as a revision:
    no ``RUN`` or ``COPY`` that does not use them may be done again because of them.
    """
    steps, names, changing = parse_recipe(recipe), tuple(manifests), set(per_build)
    warnings = []
    for number, step in enumerate(steps):
        later = steps[number + 1 :]
        if step.kind == "COPY":
            others = [s for s in step.sources if not _matches(posixpath.basename(s), names)]
            install = next((s for s in later if s.kind == "RUN" and installs.search(s.text)), None)
            if others and install:
                what = "everything" if "." in others else ", ".join(others)
                reason = f"copies {what} before the installation in line {install.line}"
                warnings.append(LayerWarning(step.line, reason))
        elif step.kind in ("ARG", "ENV") and (name := step.text.partition("=")[0]) in changing:
            # An ARG counts as an input of every later RUN; an ENV of every later step.
            affected = ("RUN",) if step.kind == "ARG" else ("RUN", "COPY")
            for other in later:
                if other.kind in affected and name not in _names_in(other.text):
                    reason = f"{name} is new in every build, so line {other.line} is never cached"
                    warnings.append(LayerWarning(step.line, reason))
                    break
    return warnings


def simulate_builds(
    recipe: str,
    files: Mapping[str, int],
    changes: Iterable[SourceChange] = (),
    *,
    run_bytes: Mapping[str, int] | None = None,
) -> list[SimulatedBuild]:
    """A build of ``files`` (path -> size) with an empty cache, then one after each change.

    Changes add up. ``run_bytes`` gives the size of what a command leaves behind, by its text;
    others count 0. A step is taken from the cache if the same step with the same input followed
    the same steps in any earlier build.

    Raises :class:`RecipeError` if a ``COPY`` finds nothing, or if an argument that a change sets
    or a command in ``run_bytes`` is not in the recipe.
    """
    steps, sizes = parse_recipe(recipe), dict(run_bytes or {})
    unknown = sizes.keys() - {step.text for step in steps if step.kind == "RUN"}
    if unknown:
        raise RecipeError(f"not a RUN command of the recipe: {', '.join(sorted(unknown))}")
    declared = {step.text.partition("=")[0] for step in steps if step.kind == "ARG"}
    now = {path: (1, size) for path, size in files.items()}
    args: dict[str, str] = {}
    cache: set[bytes] = set()
    builds = []
    for change in (SourceChange(), *changes):
        if change.args.keys() - declared:
            raise RecipeError(f"no ARG for {', '.join(sorted(change.args.keys() - declared))}")
        args.update(change.args)
        for path, size in change.files.items():
            version = now.get(path, (0, 0))[0] + 1
            now[path] = (version, -1 if size is None else size)
        present = {path: entry for path, entry in now.items() if entry[1] >= 0}
        builds.append(_build(steps, present, args, sizes, cache))
    return builds


def _expand(text: str, values: Mapping[str, str]) -> str:
    """``text`` with the variables that have a value put in."""
    return _VARIABLE.sub(lambda m: values.get(m[1] or m[2], m[0]), text)


def _build(
    steps: list[BuildStep],
    files: Mapping[str, tuple[int, int]],
    given: Mapping[str, str],
    sizes: Mapping[str, int],
    cache: set[bytes],
) -> SimulatedBuild:
    args: dict[str, str] = {}
    env: dict[str, str] = {}
    content: dict[str, str] = {}
    rebuilt, shipped, folder, folders, key = [], 0, "/", {"/"}, b""
    for step in steps:
        if step.kind == "ARG":  # an input of the steps that use it, not a step of its own
            name, _, default = step.text.partition("=")
            args[name] = given.get(name, default)
            continue
        values = {**args, **env}
        text = _expand(step.text, values)
        inputs, size = [step.kind, text], 0
        if step.kind == "FROM":
            args = {}  # those from before are not known to the steps after it
        elif step.kind == "ENV":
            name, _, value = text.partition("=")
            env[name] = value
        elif step.kind == "WORKDIR":
            folder = posixpath.normpath(posixpath.join(folder, text))
            folders.add(folder)
        elif step.kind == "RUN":
            inputs += [f"{name}={value}" for name, value in sorted(args.items())]
            size = sizes.get(step.text, 0)
            content[f"RUN {step.text}"] = text
        elif step.kind == "COPY":
            for path, place in _copied(step, files, folder, folders, content):
                version, length = files[path]
                content[place] = f"{path} version {version}"
                inputs.append(f"{place} {content[place]}")
                size += length
        key = hashlib.sha256(key + "\0".join(inputs).encode()).digest()
        if key not in cache:
            cache.add(key)
            rebuilt.append(step.line)
            shipped += size
    return SimulatedBuild(tuple(rebuilt), shipped, content)


def _copied(
    step: BuildStep,
    files: Mapping[str, object],
    folder: str,
    folders: set[str],
    content: Mapping[str, str],
) -> list[tuple[str, str]]:
    """Each file that a ``COPY`` takes, and the path that it gets in the image."""
    target = posixpath.normpath(posixpath.join(folder, step.target))
    into = (
        step.target.endswith("/")
        or len(step.sources) > 1
        or target in folders
        or any(place.startswith(target + "/") for place in content)
    )
    found = []
    for source in step.sources:
        if source in files:
            name = posixpath.join(target, posixpath.basename(source)) if into else target
            found.append((source, name))
            continue
        start = "" if source == "." else source + "/"
        below = sorted(path for path in files if path.startswith(start))
        if not below:
            raise RecipeError(f"line {step.line}: nothing to copy for {source}")
        found += [(path, posixpath.join(target, path[len(start) :])) for path in below]
    return found


def _whole_lines(recipe: str) -> Iterator[tuple[int, str]]:
    begin, waiting = 0, ""
    for number, raw in enumerate(recipe.splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        begin = begin or number
        if line.endswith("\\"):
            waiting += line[:-1].rstrip() + " "
            continue
        yield begin, waiting + line
        begin, waiting = 0, ""
    if waiting:
        raise RecipeError(f"line {begin}: goes on after the end of the recipe")


def _step(line: int, text: str) -> BuildStep:
    kind, _, rest = text.partition(" ")
    kind, rest = kind.upper(), rest.strip()
    if not rest or kind not in ("FROM", "ARG", "ENV", "WORKDIR", "COPY", "RUN", *_DESCRIBING):
        raise RecipeError(f"line {line}: not supported: {text}")
    if kind == "COPY":
        words = rest.split()
        if len(words) < 2 or re.search(r"(^|\s)--|[*?\[\]$\"']", rest):
            raise RecipeError(f"line {line}: only COPY source ... target with plain names: {text}")
        sources = tuple(posixpath.normpath(word.strip("/") or ".") for word in words[:-1])
        return BuildStep(line, kind, rest, sources, words[-1])
    if kind == "FROM" and " " in rest:
        raise RecipeError(f"line {line}: only FROM image: {text}")
    if (kind == "ARG" and " " in rest) or (kind == "ENV" and not re.match(r"\w+=\S*$", rest)):
        raise RecipeError(f"line {line}: one name=value in a line, without spaces: {text}")
    return BuildStep(line, kind, rest)


def _matches(name: str, patterns: tuple[str, ...]) -> bool:
    return any(fnmatchcase(name, pattern) for pattern in patterns)


def _names_in(text: str) -> set[str]:
    return {first or second for first, second in _VARIABLE.findall(text)}
