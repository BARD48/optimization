"""A throw-away PostgreSQL server for the tests and benchmarks that need a real one.

``python scripts/postgres.py up``    start it (needs Docker) and print its address
``python scripts/postgres.py dsn``   print the address of the running one
``python scripts/postgres.py down``  remove it, and nothing else

Its data lives in memory, it listens on a random port of 127.0.0.1 only, its password is random,
and no volume is left behind. Put the address in ``VELOPT_TEST_DSN``::

    export VELOPT_TEST_DSN="$(python scripts/postgres.py up)"          # sh
    $env:VELOPT_TEST_DSN = python scripts/postgres.py up               # PowerShell
"""

from __future__ import annotations

import json
import os
import secrets
import subprocess
import sys
import time

NAME = "velopt-postgres-test"
IMAGE = "postgres:18-alpine"
START_SECONDS = 60.0


class DockerError(RuntimeError):
    """Docker is missing, or refused what was asked."""


def docker(*arguments: str, extra: dict[str, str] | None = None) -> str:
    """Run one docker command and return what it printed."""
    try:
        done = subprocess.run(
            ["docker", *arguments],
            capture_output=True,
            text=True,
            check=False,
            env={**os.environ, **(extra or {})},
        )
    except FileNotFoundError:
        raise DockerError("docker is not installed") from None
    if done.returncode != 0:
        raise DockerError(done.stderr.strip() or f"docker {arguments[0]} failed")
    return done.stdout.strip()


def dsn() -> str:
    """The address of the running server. Raises :class:`DockerError` when there is none."""
    facts = json.loads(docker("container", "inspect", NAME))[0]
    password = next(
        value.partition("=")[2]
        for value in facts["Config"]["Env"]
        if value.startswith("POSTGRES_PASSWORD=")
    )
    bound = (facts["NetworkSettings"]["Ports"].get("5432/tcp") or [None])[0]
    if bound is None:
        raise DockerError(f"{NAME} is not running")
    return f"postgresql://postgres:{password}@127.0.0.1:{bound['HostPort']}/postgres"


def up() -> str:
    """Start the server, wait until it accepts connections and return its address."""
    docker(
        *("run", "--detach", "--rm", "--name", NAME),
        *("--publish", "127.0.0.1::5432"),
        # The image keeps its data below this folder; in memory there is no volume to forget.
        *("--tmpfs", "/var/lib/postgresql"),
        *("--env", "POSTGRES_PASSWORD"),
        IMAGE,
        # Given through the environment, so the password is on no command line.
        extra={"POSTGRES_PASSWORD": secrets.token_urlsafe(24)},
    )
    deadline = time.monotonic() + START_SECONDS
    while True:
        try:
            # The server that prepares the data directory listens on no TCP port, so this
            # answers only when the real one is there.
            docker("exec", NAME, "pg_isready", "--host", "127.0.0.1", "--username", "postgres")
            return dsn()
        except DockerError as error:
            if time.monotonic() > deadline:
                down()
                raise DockerError(f"the server did not start: {error}") from None
            time.sleep(0.25)


def down() -> str:
    docker("rm", "--force", NAME)
    return f"{NAME} removed"


def main(arguments: list[str]) -> int:
    commands = {"up": up, "down": down, "dsn": dsn}
    if len(arguments) != 1 or arguments[0] not in commands:
        print(__doc__, file=sys.stderr)
        return 2
    try:
        print(commands[arguments[0]]())
    except DockerError as error:
        print(error, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
