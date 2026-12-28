"""Check two recipes with the same steps, and count what a few commits rebuild."""

from __future__ import annotations

from velopt.io.layer_order import SourceChange, check_layers, simulate_builds
from velopt.io.layer_order.benchmark import LAYERED, RUN_BYTES, USUAL

FILES = {"requirements.txt": 700, "main.py": 900, "app/views.py": 4_000}
COMMITS = {
    "a source file": SourceChange({"app/views.py": 4_100}, {"REVISION": "2"}),
    "the dependencies": SourceChange({"requirements.txt": 720}, {"REVISION": "3"}),
    "nothing but the revision": SourceChange({}, {"REVISION": "4"}),
}


def main() -> None:
    for name, recipe in (("one copy, then install", USUAL), ("dependencies first", LAYERED)):
        print(f"{name}\n")
        for number, line in enumerate(recipe.splitlines(), 1):
            print(f"  {number:2} {line}")
        print()
        for warning in check_layers(recipe, per_build=["REVISION"]):
            print(f"  warning, line {warning.line}: {warning.reason}")
        builds = simulate_builds(recipe, FILES, COMMITS.values(), run_bytes=RUN_BYTES)
        for change, build in zip(("first build", *COMMITS), builds, strict=True):
            lines = ", ".join(map(str, build.rebuilt)) or "nothing"
            print(f"  {change:25} {build.shipped_bytes / 1e6:6.1f} MB, lines {lines}")
        print()


if __name__ == "__main__":
    main()
