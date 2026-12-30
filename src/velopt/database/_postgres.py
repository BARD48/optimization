"""A schema of its own on a disposable PostgreSQL server, for examples, benchmarks and tests.

The server's address comes from the environment (see ``scripts/postgres.py``). No technique needs
this module: ``optimized.py`` files stand alone.
"""

from __future__ import annotations

import asyncio
import os
import secrets
import sys
import time
from collections.abc import Coroutine, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from importlib.util import find_spec
from typing import TYPE_CHECKING, Any, TypeVar

if TYPE_CHECKING:
    import psycopg

VARIABLE = "VELOPT_TEST_DSN"
T = TypeVar("T")


def unavailable() -> str | None:
    """Why no server can be used here, or ``None`` when one can."""
    if find_spec("psycopg") is None:
        return "psycopg is not installed"
    if not os.environ.get(VARIABLE):
        return f"no PostgreSQL server: set {VARIABLE} (python scripts/postgres.py up)"
    return None


def async_runner() -> asyncio.Runner:
    """A runner whose event loop psycopg accepts; the default one of Windows is not."""
    return asyncio.Runner(
        loop_factory=asyncio.SelectorEventLoop if sys.platform == "win32" else None
    )


def run_async(work: Coroutine[Any, Any, T]) -> T:
    """``asyncio.run`` for work that uses psycopg."""
    with async_runner() as runner:
        return runner.run(work)


@dataclass(frozen=True)
class Scratch:
    """A schema that exists for one test. Connections made with ``dsn`` work inside it."""

    name: str
    dsn: str
    #: The connection that made the schema, for questions about the others. Not counted by them.
    admin: psycopg.Connection[Any]

    def connect(self, **options: Any) -> psycopg.Connection[Any]:
        """A connection in autocommit mode, unless told otherwise."""
        import psycopg

        return psycopg.connect(self.dsn, **{"autocommit": True, **options})

    async def connect_async(self, **options: Any) -> psycopg.AsyncConnection[Any]:
        import psycopg

        return await psycopg.AsyncConnection.connect(self.dsn, **{"autocommit": True, **options})

    def sessions(self) -> int:
        """How many connections made with ``dsn`` the server still has."""
        row = self.admin.execute(
            "SELECT count(*) FROM pg_stat_activity WHERE application_name = %s", (self.name,)
        ).fetchone()
        return int(row[0]) if row else 0

    def none_left(self, seconds: float = 5.0) -> bool:
        """Whether every such connection ends in time; the server needs a moment to notice."""
        deadline = time.monotonic() + seconds
        while self.sessions():
            if time.monotonic() > deadline:
                return False
            time.sleep(0.01)
        return True


@contextmanager
def scratch(*, statement_seconds: float = 20.0) -> Iterator[Scratch]:
    """Create a schema and drop it, with everything in it, at the end.

    No statement may run longer than ``statement_seconds``, so a mistake cannot hang. Connections
    that are still open at the end are cut, so dropping the schema never waits for them.
    """
    import psycopg
    from psycopg import sql
    from psycopg.conninfo import make_conninfo

    server = make_conninfo(os.environ[VARIABLE], connect_timeout=10)
    name = f"velopt_{secrets.token_hex(6)}"
    options = f"-c search_path={name} -c statement_timeout={int(statement_seconds * 1000)}"
    with psycopg.connect(server, autocommit=True) as admin:
        admin.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(name)))
        try:
            dsn = make_conninfo(server, options=options, application_name=name)
            yield Scratch(name, dsn, admin)
        finally:
            admin.execute(
                "SELECT pg_terminate_backend(pid, 5000) FROM pg_stat_activity"
                " WHERE application_name = %s",
                (name,),
            )
            admin.execute("SET client_min_messages = warning")
            admin.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(name)))
