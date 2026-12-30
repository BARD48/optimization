"""The release audit finds what it is there for, and the build hook keeps its promises."""

import importlib.util
import io
import re
import sys
import tarfile
import tomllib
import zipfile
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parents[2] / "scripts"


def _load(name):
    spec = importlib.util.spec_from_file_location(f"velopt_scripts_{name}", SCRIPTS / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def audit():
    return _load("audit_release")


# Written in pieces, so that this file does not look like a leak itself.
LEAKS = {
    "private key": "-----BEGIN RSA " + "PRIVATE KEY-----",
    "token": "gh" + "p_" + "a1B2" * 9,
    "home folder": "C:" + "\\Users\\" + "jo_public\\work",
    "private address": "192." + "168.7.7",
    "internal host": "https://db1." + "corp/x",
    "e-mail address": "somebody" + "@" + "mail.test",
}


@pytest.mark.parametrize("kind", LEAKS)
def test_a_planted_leak_is_found_and_not_repeated(audit, kind):
    text = f"first line\nsecond {LEAKS[kind]} end\n".encode()
    found = list(audit.findings([("notes.txt", text)], audit.patterns([])))
    assert f"notes.txt: line 2: {kind}" in found
    assert LEAKS[kind] not in "".join(found)


def test_a_unix_home_folder_is_found_too(audit):
    text = ("/ho" + "me/jo_public/x").encode()
    assert list(audit.findings([("a", text)], audit.patterns([])))


def test_ordinary_text_is_left_alone(audit):
    text = b"http://127.0.0.1:8000 a@example.org 1x@users.noreply.github.com /home/user/x v10.2\n"
    assert list(audit.findings([("a", text)], audit.patterns([]))) == []


def test_added_decorators_and_no_reply_addresses_are_no_addresses(audit, monkeypatch):
    shown = b"\n+".join([b"By: A <noreply@mail.test>", b"@pytest.fixture", b"def one():"])
    monkeypatch.setattr(audit, "_git", lambda *given: b"abc\n" if "rev-list" in given else shown)
    assert list(audit.findings(audit.history(), audit.patterns([]))) == []
    leak = b"+to: " + LEAKS["e-mail address"].encode()
    monkeypatch.setattr(audit, "_git", lambda *given: b"abc\n" if "rev-list" in given else leak)
    assert list(audit.findings(audit.history(), audit.patterns([]))) == [
        "commit abc: line 1: e-mail address"
    ]


def test_private_words_are_reported_by_number_only(audit):
    rules = audit.patterns(["", "Zanzibar"])
    found = list(audit.findings([("a", b"the zanzibarProject")], rules))
    assert found == ["a: line 1: private word 2"]


def test_the_word_list_must_stay_outside(audit, capsys):
    with pytest.raises(SystemExit):
        audit.main(["--words", str(SCRIPTS / "audit_release.py")])
    assert "outside the repository" in capsys.readouterr().err


def test_archives_are_opened(audit, tmp_path, capsys):
    leak = LEAKS["private address"].encode()
    with zipfile.ZipFile(tmp_path / "a.whl", "w") as archive:
        archive.writestr("package/config.py", leak)
    with tarfile.open(tmp_path / "a.tar.gz", "w:gz") as archive:
        member = tarfile.TarInfo("a/config.py")
        member.size = len(leak)
        archive.addfile(member, io.BytesIO(leak))
    assert audit.main([str(tmp_path / "a.whl"), str(tmp_path / "a.tar.gz")]) == 1
    printed = capsys.readouterr().out
    assert "a.whl:package/config.py" in printed
    assert "a.tar.gz:a/config.py" in printed


@pytest.fixture(scope="module")
def hook_module():
    pytest.importorskip("hatchling")
    return _load("build_native")


def _hook(hook_module, root):
    hook = object.__new__(hook_module.NativeBuildHook)
    hook.__dict__["_BuildHookInterface__root"] = str(root)
    return hook


def test_without_the_switch_the_wheel_stays_pure(hook_module, monkeypatch, tmp_path):
    monkeypatch.delenv("VELOPT_BUILD_NATIVE", raising=False)
    data = {"force_include": {}}
    _hook(hook_module, tmp_path).initialize("standard", data)
    assert data == {"force_include": {}}


def test_with_the_switch_a_missing_compiler_is_an_error(hook_module, monkeypatch, tmp_path):
    monkeypatch.setenv("VELOPT_BUILD_NATIVE", "1")
    monkeypatch.delenv("CARGO", raising=False)
    monkeypatch.setenv("PATH", str(tmp_path))
    with pytest.raises(RuntimeError, match="needs cargo"):
        _hook(hook_module, tmp_path).initialize("standard", {"force_include": {}})


def test_what_cargo_leaves_is_packed_and_tagged(hook_module, monkeypatch, tmp_path):
    (tmp_path / "native").mkdir()
    target = tmp_path / "out"
    asked = []

    def cargo(command, cwd, check, env):
        asked.append((command, Path(cwd).name, check, env["CARGO_ENCODED_RUSTFLAGS"]))
        (target / "release").mkdir(parents=True)
        name = hook_module.LIBRARY.get(sys.platform, "libvelopt_native.so")
        (target / "release" / name).write_bytes(b"compiled")

    monkeypatch.setenv("VELOPT_BUILD_NATIVE", "1")
    monkeypatch.setenv("CARGO", "cargo")
    monkeypatch.setenv("RUSTFLAGS", "-Copt-level=3")
    monkeypatch.delenv("CARGO_ENCODED_RUSTFLAGS", raising=False)
    monkeypatch.setenv("CARGO_TARGET_DIR", str(target))
    monkeypatch.setenv("VELOPT_PLATFORM_TAG", "manylinux_2_28_x86_64")
    monkeypatch.setattr(hook_module.subprocess, "run", cargo)
    data = {"force_include": {}}
    _hook(hook_module, tmp_path).initialize("standard", data)
    ((command, folder, check, flags),) = asked
    assert "--locked" in command
    assert (folder, check) == ("native", True)
    # No path of the building machine in the binary, and what was given is kept.
    assert flags.split("\x1f")[0] == "-Copt-level=3"
    assert f"--remap-path-prefix={tmp_path / 'native'}=native" in flags.split("\x1f")
    packed = {Path(name).name: place for name, place in data["force_include"].items()}
    assert packed.pop("THIRD_PARTY_LICENSES.txt") == "velopt/_native_licenses.txt"
    assert list(packed.values()) == [f"velopt/{hook_module.MODULE}"]
    assert data["pure_python"] is False
    assert data["tag"] == "cp311-abi3-manylinux_2_28_x86_64"


def _package(tmp_path, name, *needs, kind="lib", source="index", licence="LICENSE-MIT"):
    """A package as ``cargo metadata`` describes it, and its folder; ``needs`` are (name, kind)."""
    folder = tmp_path / name
    folder.mkdir()
    if licence:
        (folder / licence).write_text(f"\nTerms of {name}  \n", encoding="utf-8")
    package = {
        "id": name,
        "name": name,
        "version": "1.0.0",
        "license": "MIT",
        "source": source,
        "manifest_path": str(folder / "Cargo.toml"),
        "targets": [{"kind": [kind]}],
    }
    deps = [{"pkg": pkg, "dep_kinds": [{"kind": use}]} for pkg, use in needs]
    return package, {"id": name, "deps": deps}


def test_the_notices_cover_what_is_linked_and_nothing_else(tmp_path):
    made = [
        _package(tmp_path, "velopt-python", ("zip", None), ("cc", "build"), source=None),
        _package(tmp_path, "zip", ("crc", None), ("derive", None), ("bench", "dev")),
        _package(tmp_path, "crc", ("zip", None), licence="LICENSE"),
        _package(tmp_path, "derive", ("syn", None), kind="proc-macro"),
        *(_package(tmp_path, name) for name in ("cc", "bench", "syn", "unrelated")),
    ]
    packages, nodes = zip(*made, strict=True)
    script = _load("native_licenses")
    linked = script.linked({"packages": packages, "resolve": {"nodes": nodes}})
    assert [package["name"] for package in linked] == ["crc", "zip"]
    assert "crc 1.0.0 (MIT)" in script.notice(linked[0])
    assert script.notice(linked[1]).endswith("\n\nTerms of zip\n")


def test_a_crate_without_a_licence_file_is_not_passed_over(tmp_path):
    package, _ = _package(tmp_path, "bare", licence=None)
    with pytest.raises(SystemExit, match="bare ships no licence"):
        _load("native_licenses").notice(package)


def test_the_notices_name_every_linked_version_in_the_lock_file():
    native = SCRIPTS.parent / "native"
    locked = tomllib.loads((native / "Cargo.lock").read_text(encoding="utf-8"))["package"]
    versions = {(package["name"], package["version"]) for package in locked}
    text = (native / "THIRD_PARTY_LICENSES.txt").read_text(encoding="utf-8")
    named = re.findall(r"^={80}\n(\S+) (\S+) \(.+\)$", text, re.MULTILINE)
    assert set(named) <= versions
    assert {"flate2", "pyo3", "zlib-rs"} <= {name for name, _ in named}
