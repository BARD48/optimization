"""Look for what must not be published: secrets, personal paths, machine names, private words.

    python scripts/audit_release.py                      # files git would publish
    python scripts/audit_release.py dist/*.whl dist/*.tar.gz
    python scripts/audit_release.py --history            # also every commit of this branch
    python scripts/audit_release.py --words FILE         # FILE is kept outside the repository

A finding names the file, the line and the kind of finding, never the text itself, so that the
output can be shared. Words from ``--words`` are reported by their line number in that file.
"""

from __future__ import annotations

import argparse
import getpass
import io
import platform
import re
import subprocess
import sys
import tarfile
import zipfile
from collections.abc import Iterable, Iterator
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

PATTERNS = {
    "private key": rb"-----BEGIN [A-Z ]*PRIVATE KEY-----",
    "token": rb"\b(?:gh[pousr]_[A-Za-z0-9]{30,}|github_pat_\w{30,}|sk-[A-Za-z0-9_-]{24,}"
    rb"|xox[abprs]-[\w-]{10,}|AKIA[0-9A-Z]{16}|AIza[\w-]{35}|pypi-[\w-]{40,}"
    rb"|eyJ[\w-]{10,}\.eyJ[\w-]{10,}\.[\w-]{10,})",
    "home folder": rb"(?i:[A-Z]:[\\/]{1,2}Users[\\/]{1,2}(?!me\b|name\b|you\b|somebody\b)\w"
    rb"|/(?:home|Users)/(?!me\b|name\b|you\b|user\b|somebody\b)\w)",
    # Without the two textbook examples, which tests of address checks need.
    "private address": rb"\b(?!10\.0\.0\.\d{1,2}\b|192\.168\.1\.1\b)"
    rb"(?:10(?:\.\d{1,3}){3}|192\.168(?:\.\d{1,3}){2}"
    rb"|172\.(?:1[6-9]|2\d|3[01])(?:\.\d{1,3}){2})\b",
    "internal host": rb"(?i)https?://[\w.-]+\.(?:internal|intranet|corp|lan)\b",
    "e-mail address": rb"(?i)(?<![\w.+-])(?!noreply@)[\w.+-]+@(?!example\.|(?:[\w-]+\.)+example\b"
    rb"|users\.noreply\.github\.com)[\w-]+\.[a-z]{2,}\b",
}
COMMON_LOGINS = {"root", "user", "admin", "runner", "ubuntu", "build", "docker", "vscode"}


def patterns(words: Iterable[str]) -> dict[str, re.Pattern[bytes]]:
    found = {name: re.compile(pattern) for name, pattern in PATTERNS.items()}
    login = getpass.getuser()
    if len(login) >= 4 and login.lower() not in COMMON_LOGINS:
        found["login name"] = re.compile(rb"(?i)\b" + re.escape(login.encode()) + rb"\b")
    host = platform.node()
    if len(host) >= 4:
        found["machine name"] = re.compile(rb"(?i)\b" + re.escape(host.encode()) + rb"\b")
    for number, word in enumerate(words, 1):
        if word.strip():
            inner = re.escape(word.strip().encode())
            found[f"private word {number}"] = re.compile(rb"(?i)(?<![a-z0-9])" + inner)
    return found


def _git(*arguments: str) -> bytes:
    return subprocess.run(["git", *arguments], cwd=ROOT, capture_output=True, check=True).stdout


def tracked_and_new() -> Iterator[tuple[str, bytes]]:
    """Every file that ``git add --all`` would publish, with its name as the first line."""
    listed = _git("ls-files", "-z", "--cached", "--others", "--exclude-standard")
    for name in filter(None, listed.decode().split("\0")):
        path = ROOT / name
        if path.is_file():
            yield name, name.encode() + b"\n" + path.read_bytes()


def archive_members(path: Path) -> Iterator[tuple[str, bytes]]:
    if path.suffix in {".whl", ".zip"}:
        with zipfile.ZipFile(path) as archive:
            for item in archive.infolist():
                yield f"{path.name}:{item.filename}", archive.read(item)
        return
    with tarfile.open(path) as archive:
        for member in archive:
            owner = f"{member.uname} {member.gname}\n".encode()
            handle = archive.extractfile(member)
            content = handle.read() if handle else b""
            yield f"{path.name}:{member.name}", owner + member.name.encode() + b"\n" + content


def history() -> Iterator[tuple[str, bytes]]:
    """Messages, people and changed lines of the commits that no remote has yet."""
    for commit in _git("rev-list", "HEAD", "--not", "--remotes").decode().split():
        shown = _git("show", "--format=fuller", "--text", commit)
        # Without the sign in front, or an added "@decorator.name" looks like an address.
        yield f"commit {commit[:10]}", re.sub(rb"(?m)^[+-]", b" ", shown)


def findings(
    sources: Iterable[tuple[str, bytes]], rules: dict[str, re.Pattern[bytes]]
) -> Iterator[str]:
    for name, content in sources:
        for kind, pattern in rules.items():
            for match in pattern.finditer(content):
                line = content.count(b"\n", 0, match.start()) + 1
                yield f"{name}: line {line}: {kind}"


def main(argv: list[str] | None = None) -> int:
    options = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    options.add_argument("archives", nargs="*", type=Path)
    options.add_argument("--history", action="store_true")
    options.add_argument("--words", type=Path, help="private words, one a line, kept elsewhere")
    options.add_argument("--allow", action="append", default=[], metavar="KIND")
    chosen = options.parse_args(argv)
    words: list[str] = []
    if chosen.words:
        if ROOT in chosen.words.resolve().parents:
            options.error("keep the list of private words outside the repository")
        words = chosen.words.read_text(encoding="utf-8").splitlines()
    rules = {k: v for k, v in patterns(words).items() if k not in chosen.allow}
    problems, scanned = [], 0

    def counted(sources: Iterable[tuple[str, bytes]]) -> Iterator[tuple[str, bytes]]:
        nonlocal scanned
        for item in sources:
            scanned += 1
            yield item

    if chosen.archives:
        for path in chosen.archives:
            problems += findings(counted(archive_members(path)), rules)
    else:
        problems += findings(counted(tracked_and_new()), rules)
    if chosen.history:
        problems += findings(counted(history()), rules)
    output = io.StringIO()
    for problem in problems:
        print(problem, file=output)
    print(f"{scanned} items, {len(rules)} rules, {len(problems)} findings", file=output)
    sys.stdout.write(output.getvalue())
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
