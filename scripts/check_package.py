"""Build Velopt, install it into an empty environment and use it there, away from the checkout.

    python scripts/check_package.py                # pure Python wheel and sdist
    python scripts/check_package.py --native       # with the compiled extension (needs cargo)
    python scripts/check_package.py --extras all   # with optional packages, every example runs
    python scripts/check_package.py --keep DIST    # leave the built files in DIST

Needs the ``build`` package and access to a package index for the build tool itself.
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
UNWANTED = (".pyc", ".pyo", ".log", ".env", ".DS_Store")


def run(*command: str | Path, cwd: Path, env: dict[str, str] | None = None) -> str:
    print("$", " ".join(Path(str(part)).name for part in command), flush=True)
    done = subprocess.run(
        [str(part) for part in command],
        cwd=cwd,
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    if done.returncode != 0:
        sys.stderr.write(done.stdout[-4000:] + done.stderr[-4000:])
        raise SystemExit(f"failed with {done.returncode}")
    return done.stdout


def expect(condition: bool, message: str) -> None:
    if not condition:
        raise SystemExit(f"not as expected: {message}")


def inspect_archives(wheel: Path, sdist: Path, native: bool) -> None:
    with zipfile.ZipFile(wheel) as archive:
        inside = archive.namelist()
    compiled = [name for name in inside if name.startswith("velopt/_native.") and "pyi" not in name]
    expect(len(compiled) == native, f"compiled extension in the wheel: {compiled}")
    expect(wheel.name.endswith("-py3-none-any.whl") != native, f"wheel tag of {wheel.name}")
    notices = "velopt/_native_licenses.txt" in inside
    expect(notices == native, "notices of linked Rust code are where that code is")
    expect("velopt/catalog.toml" in inside, "the catalog is in the wheel")
    expect("velopt/py.typed" in inside, "type information is in the wheel")
    expect(any(name.endswith("licenses/LICENSE") for name in inside), "the licence is in the wheel")
    top = {name.split("/")[0] for name in inside}
    expect(len(top) == 2 and "velopt" in top, f"only the package and its metadata: {sorted(top)}")
    with tarfile.open(sdist) as archive:
        sources = archive.getnames()
    for needed in (
        "native/Cargo.toml",
        "native/Cargo.lock",
        "native/THIRD_PARTY_LICENSES.txt",
        "catalog.toml",
        "LICENSE",
        "README.md",
    ):
        expect(any(name.endswith(f"/{needed}") for name in sources), f"{needed} is in the sdist")
    bad = [name for name in inside + sources if name.endswith(UNWANTED) or "/target/" in name]
    expect(not bad, f"unwanted files: {bad[:5]}")


def use(python: Path, away: Path, *, native: bool, extras: str) -> None:
    """What a user does first, from a folder that has nothing to do with the checkout."""
    clean = {k: v for k, v in os.environ.items() if not k.startswith(("PYTHON", "VELOPT"))}

    def velopt(*arguments: str) -> str:
        return run(python, "-m", "velopt", *arguments, cwd=away, env=clean)

    where = run(python, "-c", "import velopt; print(velopt.__file__)", cwd=away, env=clean)
    expect("site-packages" in where, f"velopt comes from the environment, not from {where}")
    expect(velopt("--version").startswith("velopt "), "the version is printed")
    expect("caching." in velopt("list"), "techniques are listed")
    expect("## Problem" in velopt("info", "imaging.direct_png"), "a technique is explained")
    seen = velopt("check")
    expect("0 problems" in seen, "the installed package passes its own check")
    wanted = "present" if native else "not installed"
    expect(f"compiled extension: {wanted}" in seen, "the extension is where it should be")
    velopt("bench", "native.selective_json", "--quick")
    velopt("copy", "caching.ttl_cache", str(away / "mine"))
    run(python, away / "mine" / "ttl_cache.py", cwd=away, env=clean)
    if extras:
        velopt("demo", "imaging.direct_png")
        velopt("bench", "imaging.direct_png", "--quick")


def main() -> int:
    options = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    options.add_argument("--native", action="store_true")
    options.add_argument("--extras", default="", help="for example: all")
    options.add_argument("--keep", type=Path, metavar="DIST")
    options.add_argument("--tests", action="store_true", help="run tests/native on what was built")
    chosen = options.parse_args()
    with tempfile.TemporaryDirectory(prefix="velopt-package-") as folder:
        work = Path(folder)
        dist = work / "dist"
        env = {**os.environ, "VELOPT_BUILD_NATIVE": "1" if chosen.native else "0"}
        run(sys.executable, "-m", "build", "--outdir", dist, ROOT, cwd=work, env=env)
        (wheel,), (sdist,) = list(dist.glob("*.whl")), list(dist.glob("*.tar.gz"))
        inspect_archives(wheel, sdist, chosen.native)
        away = work / "elsewhere"
        away.mkdir()
        for name, source in (("wheel", wheel), ("sdist", sdist)):
            run(sys.executable, "-m", "venv", work / name, cwd=work)
            scripts = work / name / ("Scripts" if sys.platform == "win32" else "bin")
            python = scripts / ("python.exe" if sys.platform == "win32" else "python")
            wanted = f"{source}[{chosen.extras}]" if chosen.extras else str(source)
            run(python, "-m", "pip", "install", "--quiet", wanted, cwd=work, env=env)
            use(python, away, native=chosen.native, extras=chosen.extras)
            shutil.rmtree(away / "mine")
            if chosen.tests and name == "wheel":
                run(python, "-m", "pip", "install", "--quiet", "pytest", cwd=work)
                arguments = ("-m", "pytest", ROOT / "tests" / "native", "-o", "pythonpath=.")
                print(run(python, *arguments, cwd=ROOT).strip().splitlines()[-1])
            print(f"{name}: works in an empty environment")
        if chosen.keep:
            chosen.keep.mkdir(parents=True, exist_ok=True)
            for file in (wheel, sdist):
                shutil.copy2(file, chosen.keep / file.name)
                print(chosen.keep / file.name)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
