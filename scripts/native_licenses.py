"""Collect the licences of the Rust code that ends up inside the compiled extension.

    python scripts/native_licenses.py            # rewrites native/THIRD_PARTY_LICENSES.txt
    python scripts/native_licenses.py --check    # fails if that file is out of date

The extension links its dependencies statically, so a wheel that holds it also carries their code,
and has to carry their notices. The list comes from ``cargo metadata``: normal dependencies for
every platform, without build tools and macros, which leave nothing behind. Needs cargo.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from typing import Any

NATIVE = Path(__file__).resolve().parents[1] / "native"
TARGET = NATIVE / "THIRD_PARTY_LICENSES.txt"
#: Where a crate offers a choice, the first of these that it ships is the one used here.
WANTED = ("LICENSE-MIT", "LICENSE", "LICENSE.md", "LICENSE.txt", "LICENSE-APACHE")
HEAD = """\
The compiled extension velopt._native is linked with code of the projects below; which of them
depends on the platform. Velopt itself is published under the MIT License: see LICENSE.
Written by scripts/native_licenses.py from native/Cargo.lock; do not edit it by hand.

It also contains parts of the Rust standard library, copyright The Rust Project Contributors,
which is available under the MIT License or the Apache License 2.0. Every Rust toolchain has the
full notice in share/doc/rust/COPYRIGHT-library.html; see also https://github.com/rust-lang/rust.
"""


def linked(metadata: dict[str, Any], root: str = "velopt-python") -> list[dict[str, Any]]:
    """The packages from elsewhere whose code is linked into ``root``, sorted by name."""
    packages = {package["id"]: package for package in metadata["packages"]}
    nodes = {node["id"]: node for node in metadata["resolve"]["nodes"]}
    found: set[str] = set()
    waiting = [key for key, package in packages.items() if package["name"] == root]
    while waiting:
        key = waiting.pop()
        if key in found or _is_macro(packages[key]):
            continue
        found.add(key)
        for needed in nodes[key]["deps"]:
            if any(use["kind"] is None for use in needed["dep_kinds"]):
                waiting.append(needed["pkg"])
    outside = [packages[key] for key in found if packages[key]["source"]]
    return sorted(outside, key=lambda package: (package["name"], package["version"]))


def _is_macro(package: dict[str, Any]) -> bool:
    return any("proc-macro" in target["kind"] for target in package["targets"])


def notice(package: dict[str, Any]) -> str:
    folder = Path(package["manifest_path"]).parent
    for name in WANTED:
        if (folder / name).is_file():
            text = (folder / name).read_text(encoding="utf-8")
            break
    else:
        raise SystemExit(f"{package['name']} ships no licence file; add its notice by hand")
    title = f"{package['name']} {package['version']} ({package['license']})"
    where = package.get("repository") or package.get("homepage") or ""
    body = "\n".join(line.rstrip() for line in text.strip().splitlines())
    return f"{'=' * 80}\n{title}\n{where}\n{'=' * 80}\n\n{body}\n"


def main() -> int:
    command = ["cargo", "metadata", "--locked", "--format-version", "1"]
    done = subprocess.run(command, cwd=NATIVE, capture_output=True, encoding="utf-8", check=True)
    text = "\n".join([HEAD, *map(notice, linked(json.loads(done.stdout)))])
    if sys.argv[1:] == ["--check"]:
        if not TARGET.is_file() or TARGET.read_text(encoding="utf-8") != text:
            sys.exit(f"{TARGET.name} is out of date; run python scripts/native_licenses.py")
        print(f"{TARGET.name} is up to date")
        return 0
    if sys.argv[1:]:
        sys.exit(__doc__)
    TARGET.write_text(text, encoding="utf-8", newline="\n")
    print(f"wrote {TARGET.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
