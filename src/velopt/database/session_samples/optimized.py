"""Sample what the sessions of a PostgreSQL database are doing, and add the samples up.

Statement statistics say how long statements took. They do not say whether a statement computed,
read, waited for a lock or for its client, and a transaction that stays open while doing nothing
appears in no total at all. ``pg_stat_activity`` shows all of this, but only for this moment. A
second connection reads it at a fixed interval: a state that was seen in ``n`` samples lasted about
``n`` intervals.

No statement text is kept as it was. Literals and comments are removed first, and whatever cannot
be read with certainty is cut to its first word.
"""

from __future__ import annotations

import dataclasses
import re
import threading
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Any

import psycopg

_TOKEN = re.compile(
    r"""(?P<space>\s+|--[^\n]*)
      | (?P<comment>/\*)
      | (?P<escaped>[Ee]'(?:[^'\\]|\\.|'')*(?:'|\\?$))
      | (?P<string>(?:[BbXxNn]|[Uu]&)?'(?:[^']|'')*(?:'|$))
      | (?P<quoted>(?:[Uu]&)?"(?:[^"]|"")*(?:"|$))
      | (?P<placeholder>\$\d+)
      | (?P<dollar>\$(?P<tag>(?:[^\W\d]\w*)?)\$(?:.*?\$(?P=tag)\$|.*$))
      | (?P<word>[^\W\d][\w$]*)
      | (?P<number>\.?\d(?:[eE][+-]\d|[\w.])*)
      | (?P<other>.)""",
    re.VERBOSE | re.DOTALL,
)
_COMMENT = re.compile(r"/\*|\*/")
# Statements whose words are names and keywords. Of others, such as SET, a bare word may be a value.
_PLAIN = frozenset(
    [
        "select",
        "insert",
        "update",
        "delete",
        "merge",
        "with",
        "values",
        "table",
        "copy",
        "explain",
        "call",
        "declare",
        "fetch",
        "move",
        "close",
        "lock",
        "begin",
        "start",
        "commit",
        "rollback",
        "end",
        "savepoint",
        "release",
    ]
)
_LONGEST = 300


def _statement(parts: list[tuple[str, str]]) -> str:
    """One statement from its (kind, text) tokens."""
    words = [text for kind, text in parts if kind == "word"]
    if not words:
        return ""
    if words[0].lower() not in _PLAIN:
        return " ".join(words[:2]) + " ..."
    return "".join(text for _, text in parts).strip()


def normalise(query: str) -> str:
    """``query`` without literals and comments, on one line, at most some hundred characters.

    Strings, numbers and dollar-quoted bodies become ``?``; lists of them become one. Names stay,
    also quoted ones. Statements such as ``SET`` or ``CREATE`` keep two words only. A plain string
    with a backslash in it ends nobody knows where (``standard_conforming_strings``), so then the
    first word is all that is returned. A text that was cut off is read as far as it goes.
    """
    statements: list[str] = []
    parts: list[tuple[str, str]] = []
    position = 0
    while position < len(query):
        found = _TOKEN.match(query, position)
        assert found is not None  # "other" matches any character
        kind, text = str(found.lastgroup), found.group()
        position = found.end()
        if kind == "string" and "\\" in text:
            first = re.search(r"[^\W\d]\w*", query)
            return f"{first.group()} ..." if first else ""
        if kind == "comment":
            depth = 1
            while depth:
                edge = _COMMENT.search(query, position)
                if edge is None:
                    position = len(query)
                    break
                position, depth = edge.end(), depth + (1 if edge.group() == "/*" else -1)
            kind = "space"
        if kind == "space":
            if parts and parts[-1][0] != "space":
                parts.append(("space", " "))
        elif kind in ("string", "escaped", "dollar", "number"):
            parts.append(("value", "?"))
        elif text == ";":
            statements.append(_statement(parts))
            parts = []
        else:
            parts.append((kind, text))
    statements.append(_statement(parts))
    joined = "; ".join(one for one in statements if one)
    joined = re.sub(r"\?(?: ?, ?\?)+", "?, ...", joined)
    return joined[:_LONGEST]


_SETUP = """SELECT set_config('application_name', %s, false),
  set_config('default_transaction_read_only', 'on', false),
  set_config('statement_timeout', %s, false)"""
# Without the right to see other sessions, state and kind of a session are NULL.
_SESSIONS = """
SELECT coalesce(application_name, ''), state, wait_event_type, wait_event, query_id, query,
       extract(epoch FROM clock_timestamp() - xact_start)::float8,
       extract(epoch FROM clock_timestamp() - state_change)::float8
FROM pg_stat_activity
WHERE datname = current_database() AND pid <> pg_backend_pid()
  AND (backend_type IS NULL OR backend_type IN ('client backend', 'parallel worker'))
  AND state IS DISTINCT FROM 'idle'"""
_TOTALS = """
SELECT queryid, sum(calls)::bigint, sum(total_exec_time)::float8 FROM pg_stat_statements
WHERE dbid = (SELECT oid FROM pg_database WHERE datname = current_database())
  AND queryid = ANY(%s) GROUP BY queryid"""


@dataclass(frozen=True)
class SessionGroup:
    """Sessions that were seen doing the same thing.

    ``activity`` is ``running`` (active and waiting for nothing), ``waiting`` or ``idle in
    transaction``; for the last one ``statement`` is what ran before. ``samples`` counts sightings,
    one for each session in each sample, and ``seconds`` is their estimate of session time.
    ``calls`` and ``total_ms`` come from ``pg_stat_statements`` and cover all time since its reset.
    """

    application: str
    activity: str
    wait_type: str | None
    wait_event: str | None
    query_id: int | None
    statement: str
    samples: int
    seconds: float
    peak_sessions: int
    longest_transaction: float
    longest_in_state: float
    calls: int | None = None
    total_ms: float | None = None


@dataclass(frozen=True)
class SessionReport:
    """``interval`` is the mean real time between two samples, ``longest_gap`` the longest one.

    ``failed`` samples got nothing, so the time around them is missing. ``hidden`` sightings were
    of sessions this role may not look into, ``overflow`` of groups beyond ``max_groups``.
    ``sampling_seconds`` is what the samples themselves took.
    """

    samples: int
    failed: int
    interval: float
    longest_gap: float
    sampling_seconds: float
    hidden: int
    overflow: int
    last_error: str | None
    groups: tuple[SessionGroup, ...]


@dataclass
class _Tally:
    statement: str
    samples: int = 0
    peak: int = 0
    transaction: float = 0.0
    state: float = 0.0


_Key = tuple[str, str, str | None, str | None, int | str]


class SessionSampler:
    """Reads ``pg_stat_activity`` through a connection of its own.

    ``connect`` returns a new psycopg connection. The sampler puts it in autocommit mode, so that
    every sample sees the present, makes it read only, names it ``label`` and closes it in
    :meth:`close`. When a sample fails, the connection is dropped and the next sample makes a new
    one. One thread samples; :meth:`report` may be asked from any.
    """

    def __init__(
        self,
        connect: Callable[[], psycopg.Connection[Any]],
        *,
        interval: float = 0.1,
        max_groups: int = 500,
        label: str = "velopt-sampler",
        statement_seconds: float = 2.0,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        if interval <= 0 or statement_seconds <= 0 or max_groups < 1:
            raise ValueError("interval and statement_seconds above 0, max_groups at least 1")
        self._connect, self._clock = connect, clock
        self.interval, self.max_groups, self.label = interval, max_groups, label
        self._timeout = f"{max(1, int(statement_seconds * 1000))}ms"
        self._connection: psycopg.Connection[Any] | None = None
        self._lock = threading.Lock()
        self._groups: dict[_Key, _Tally] = {}
        self._samples = self._failed = self._hidden = self._overflow = self._gaps = 0
        self._between = self._longest = self._cost = 0.0
        self._last: float | None = None
        self._error: str | None = None

    def sample(self) -> bool:
        """Take one sample. ``False`` when the server could not be asked."""
        started = self._clock()
        try:
            if self._connection is None:
                self._connection = self._connect()
                self._connection.autocommit = True
                self._connection.execute(_SETUP, (self.label, self._timeout))
            rows = self._connection.execute(_SESSIONS).fetchall()
        except (psycopg.Error, OSError) as error:
            self.close()
            with self._lock:
                self._failed += 1
                self._error = type(error).__name__  # a message could quote data
                self._last = None  # nobody watched the time until the next sample
                self._cost += self._clock() - started
            return False
        with self._lock:
            self._add(rows)
            if self._last is not None:
                self._gaps += 1
                self._between += started - self._last
                self._longest = max(self._longest, started - self._last)
            self._last = started
            self._samples += 1
            self._cost += self._clock() - started
        return True

    def _add(self, rows: list[tuple[Any, ...]]) -> None:
        seen: dict[_Key, int] = {}
        for application, state, wait_type, event, query_id, query, transaction, age in rows:
            if state is None or state == "disabled":
                self._hidden += 1
                continue
            if state.startswith("idle in transaction"):
                activity = "idle in transaction"
            else:
                activity = "waiting" if wait_type else "running"
            statement = normalise(query or "")
            if state.endswith("(aborted)"):  # it failed, maybe because it is not what it seems
                statement = statement.partition(" ")[0] + " ... (failed)"
            key = (application, activity, wait_type, event, query_id or statement)
            tally = self._groups.get(key)
            if tally is None:
                if len(self._groups) >= self.max_groups:
                    self._overflow += 1
                    continue
                tally = self._groups[key] = _Tally(statement)
            tally.samples += 1
            seen[key] = seen.get(key, 0) + 1
            tally.peak = max(tally.peak, seen[key])
            tally.transaction = max(tally.transaction, transaction or 0.0)
            tally.state = max(tally.state, age or 0.0)

    def run(self, stop: threading.Event, *, samples: int | None = None) -> None:
        """Sample every ``interval`` seconds until ``stop`` is set, or ``samples`` times.

        A sample that takes longer than the interval delays the next one; none are made up for.
        """
        due = self._clock()
        taken = 0
        while not stop.is_set() and (samples is None or taken < samples):
            self.sample()
            taken += 1
            if samples is not None and taken >= samples:
                return
            now = self._clock()
            due = max(due + self.interval, now)
            stop.wait(due - now)

    @contextmanager
    def running(self) -> Iterator[SessionSampler]:
        """Sample in a thread while the block runs, then stop, join and close."""
        stop = threading.Event()
        failure: list[BaseException] = []

        def work() -> None:
            try:
                self.run(stop)
            except BaseException as error:
                failure.append(error)

        thread = threading.Thread(target=work, name=self.label, daemon=True)
        thread.start()
        try:
            yield self
        finally:
            stop.set()
            thread.join()
            self.close()
        if failure:
            raise failure[0]

    def report(self) -> SessionReport:
        """What was seen so far, the group seen most often first."""
        with self._lock:
            interval = self._between / self._gaps if self._gaps else self.interval
            groups = [
                SessionGroup(
                    application,
                    activity,
                    wait_type,
                    event,
                    query if isinstance(query, int) else None,
                    tally.statement,
                    tally.samples,
                    tally.samples * interval,
                    tally.peak,
                    tally.transaction,
                    tally.state,
                )
                for (application, activity, wait_type, event, query), tally in self._groups.items()
            ]
            groups.sort(key=lambda group: (-group.samples, group.application, group.statement))
            return SessionReport(
                self._samples,
                self._failed,
                interval,
                self._longest,
                self._cost,
                self._hidden,
                self._overflow,
                self._error,
                tuple(groups),
            )

    def close(self) -> None:
        """Close the connection. Another sample would open a new one."""
        connection, self._connection = self._connection, None
        if connection is not None:
            connection.close()


def with_statement_totals(
    report: SessionReport, connection: psycopg.Connection[Any]
) -> SessionReport | None:
    """``report`` with ``calls`` and ``total_ms`` from ``pg_stat_statements``.

    ``None`` when that cannot be read: the extension is not installed, not loaded, or not for this
    role. Groups are matched by query identifier; those without one stay as they are.
    """
    identifiers = sorted({group.query_id for group in report.groups if group.query_id})
    try:
        with connection.transaction():  # a failure must not spoil a transaction of the caller
            rows = connection.execute(_TOTALS, (identifiers,)).fetchall()
    except (
        psycopg.errors.UndefinedTable,
        psycopg.errors.UndefinedColumn,
        psycopg.errors.ObjectNotInPrerequisiteState,
        psycopg.errors.InsufficientPrivilege,
    ):
        return None
    totals = {identifier: (calls, spent) for identifier, calls, spent in rows}
    groups = tuple(
        dataclasses.replace(
            group, calls=totals[group.query_id][0], total_ms=totals[group.query_id][1]
        )
        if group.query_id in totals
        else group
        for group in report.groups
    )
    return dataclasses.replace(report, groups=groups)
