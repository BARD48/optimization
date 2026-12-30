"""Compile ``velopt._native``, for a wheel or for this checkout.

    VELOPT_BUILD_NATIVE=1 python -m pip install .   # a wheel with the extension
    python scripts/build_native.py                  # puts it into src/velopt, for working on it
    python scripts/build_native.py --remove         # and takes it out again

The first way runs this file as a build hook of Hatchling. Without ``VELOPT_BUILD_NATIVE=1`` the
hook does nothing and the wheel is pure Python, so installing Velopt never needs a Rust compiler.
With it, the wheel is tagged for this platform and for the stable ABI of Python 3.11 and later. A
failed build is an error, never a silent fallback. The second way needs the ``hatchling`` package.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import sysconfig
from pathlib import Path
from typing import Any

from hatchling.builders.hooks.plugin.interface import BuildHookInterface

LIBRARY = {"win32": "velopt_native.dll", "darwin": "libvelopt_native.dylib"}
MODULE = "_native.pyd" if sys.platform == "win32" else "_native.abi3.so"


def compile_extension(root: Path) -> Path:
    """Build the crate in ``root/native`` and return the library that came out."""
    cargo = os.environ.get("CARGO") or shutil.which("cargo")
    if not cargo:
        raise RuntimeError("building the extension needs cargo; see https://rustup.rs")
    workspace = root / "native"
    command = [cargo, "build", "--release", "--locked", "-p", "velopt-python"]
    # Panic messages carry source paths: name the folders neutrally, not as on this machine.
    cargo_home = os.environ.get("CARGO_HOME") or str(Path.home() / ".cargo")
    given = os.environ.get("CARGO_ENCODED_RUSTFLAGS")
    flags = given.split("\x1f") if given else os.environ.get("RUSTFLAGS", "").split()
    flags += [f"--remap-path-prefix={cargo_home}=cargo"]
    flags += [f"--remap-path-prefix={workspace}=native"]
    # The encoded form survives folders with a space in their name.
    env = {**os.environ, "CARGO_ENCODED_RUSTFLAGS": "\x1f".join(flags)}
    subprocess.run(command, cwd=workspace, check=True, env=env)
    target = Path(os.environ.get("CARGO_TARGET_DIR", workspace / "target"))
    built = target / "release" / LIBRARY.get(sys.platform, "libvelopt_native.so")
    if not built.is_file():
        raise RuntimeError(f"cargo did not leave {built.name}")
    return built


def _platform_tag() -> str:
    """The wheel tag of this machine; CI may name a stricter one (for example manylinux)."""
    given = os.environ.get("VELOPT_PLATFORM_TAG")
    return given or sysconfig.get_platform().replace("-", "_").replace(".", "_")


class NativeBuildHook(BuildHookInterface):
    PLUGIN_NAME = "custom"

    def initialize(self, version: str, build_data: dict[str, Any]) -> None:
        if os.environ.get("VELOPT_BUILD_NATIVE") != "1" or version == "editable":
            return
        built = compile_extension(Path(self.root))
        build_data["force_include"][str(built)] = f"velopt/{MODULE}"
        # The extension holds other projects' code, so their notices travel with it.
        notices = Path(self.root) / "native" / "THIRD_PARTY_LICENSES.txt"
        build_data["force_include"][str(notices)] = "velopt/_native_licenses.txt"
        build_data["pure_python"] = False
        build_data["tag"] = f"cp311-abi3-{_platform_tag()}"


if __name__ == "__main__":
    checkout = Path(__file__).resolve().parents[1]
    place = checkout / "src" / "velopt" / MODULE
    if sys.argv[1:] == ["--remove"]:
        place.unlink(missing_ok=True)
        print("the checkout is pure Python")
    elif sys.argv[1:]:
        sys.exit(__doc__)
    else:
        shutil.copyfile(compile_extension(checkout), place)
        print(f"{place.relative_to(checkout).as_posix()} is in place")
