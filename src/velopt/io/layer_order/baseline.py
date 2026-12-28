"""The usual way: the recipe as one writes it down first, and no look at what it costs."""

from __future__ import annotations

from collections.abc import Sequence


def one_copy_recipe(
    base: str, install: str, per_build: str, command: str, *, steps: Sequence[str] = ()
) -> str:
    """Values of the build at the top, then one copy of everything, then the work."""
    lines = [
        f"FROM {base}",
        f"ARG {per_build}",
        "WORKDIR /app",
        "COPY . .",
        f"RUN {install}",
        *(f"RUN {step}" for step in steps),
        f"LABEL {per_build.lower()}=${per_build}",
        f"CMD {command}",
    ]
    return "\n".join(lines) + "\n"
