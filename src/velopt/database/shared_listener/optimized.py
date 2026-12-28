"""PostgreSQL notifications for many subscribers of a process, over one connection.

A connection that listens can do nothing else, so a listener per subscriber costs a server
process per subscriber. One connection can hear for all of them. What it hears is only a hint
that something changed: subscribers look at the data themselves. That makes it harmless to merge
many signals into one, and easy to survive a lost connection: afterwards everybody looks once.
"""

from __future__ import annotations

import asyncio
import contextlib
from collections.abc import AsyncIterator, Awaitable, Callable
from typing import Any, LiteralString

import psycopg
from psycopg import sql

CHANNEL = "velopt_hub"
_LONGEST_TOPIC = 7999  # bytes, PostgreSQL's limit for the text of a notification


class HubClosed(RuntimeError):
    """The hub was closed; no signal will come any more."""


def _checked(topic: str) -> str:
    if len(topic.encode()) > _LONGEST_TOPIC:
        raise ValueError(f"a topic has at most {_LONGEST_TOPIC} bytes")
    return topic


def signal(topic: str, channel: str = CHANNEL) -> tuple[LiteralString, tuple[str, str]]:
    """The arguments of ``connection.execute`` that announce a change of ``topic``.

    Run it in the transaction that makes the change: ``connection.execute(*signal("jobs"))``. The
    server delivers it when that transaction commits, and never if it is rolled back. Repeats
    within a transaction are sent once.
    """
    return "SELECT pg_notify(%s, %s)", (channel, _checked(topic))


class Subscription:
    """Wakes when ``topic`` may have changed. Made by :meth:`NotificationHub.subscribe`."""

    def __init__(self, topic: str, poll_seconds: float) -> None:
        self.topic = topic
        self._poll_seconds = poll_seconds
        self._woken = asyncio.Event()
        self._reason = "start"
        self._woken.set()  # nobody knows yet what the data looks like
        self._closed = False

    async def wait(self) -> str:
        """Return when it is time to look at the data, and say why.

        ``start`` the first time, at once; ``signal`` after one or many signals since the last
        call; ``reconnect`` when signals may have been missed; ``poll`` when nothing was heard for
        ``poll_seconds``. Read the data *after* this returns. Raises :class:`HubClosed`.
        """
        with contextlib.suppress(TimeoutError):
            async with asyncio.timeout(self._poll_seconds):
                await self._woken.wait()
        if self._closed:
            raise HubClosed("the hub is closed")
        # Asked here and not above: a signal can come in the moment in which the time runs out.
        reason = self._reason if self._woken.is_set() else "poll"
        self._woken.clear()
        return reason

    def __aiter__(self) -> Subscription:
        return self

    async def __anext__(self) -> str:
        try:
            return await self.wait()
        except HubClosed:
            raise StopAsyncIteration from None

    def _wake(self, reason: str) -> None:
        self._reason = reason  # of several, the last one is told
        self._woken.set()

    def _close(self) -> None:
        self._closed = True
        self._woken.set()


class NotificationHub:
    """Listens on one connection for all subscribers of one event loop.

    ``connect`` opens that connection. It must be a direct one: behind a pooler that shares
    sessions between transactions, ``LISTEN`` is lost. Set a ``connect_timeout`` in it. The
    connection is replaced whenever it fails, after pauses that double up to ``longest_pause``.

    Without a connection the subscribers go on at the slow pace of ``poll_seconds``. Every
    ``check_seconds`` the hub asks the server for a sign of life, because a connection that is cut
    in the middle of the network looks exactly like a quiet one. If the answer does not come
    within ``answer_seconds``, the connection is given up.
    """

    def __init__(
        self,
        connect: Callable[[], Awaitable[psycopg.AsyncConnection[Any]]],
        *,
        channel: str = CHANNEL,
        poll_seconds: float = 30.0,
        check_seconds: float = 15.0,
        answer_seconds: float = 10.0,
        first_pause: float = 0.1,
        longest_pause: float = 10.0,
        sleep: Callable[[float], Awaitable[object]] = asyncio.sleep,
    ) -> None:
        times = (poll_seconds, check_seconds, answer_seconds, first_pause)
        if min(times) <= 0 or longest_pause < first_pause:
            raise ValueError("times must be positive, and longest_pause not below first_pause")
        if not 0 < len(channel.encode()) < 64:
            raise ValueError("a channel's name has 1 to 63 bytes")
        self._connect, self._channel, self._sleep = connect, channel, sleep
        self._poll_seconds = poll_seconds
        self._check_seconds, self._answer_seconds = check_seconds, answer_seconds
        self._first_pause, self._longest_pause = first_pause, longest_pause
        self._subscriptions: dict[str, set[Subscription]] = {}
        self._task: asyncio.Task[None] | None = None
        self._closed = False
        #: Whether signals are heard at this moment, and why the last connection ended.
        self.listening = False
        self.last_error: Exception | None = None

    async def __aenter__(self) -> NotificationHub:
        if self._closed or self._task is not None:
            raise RuntimeError("a hub is opened once")
        self._task = asyncio.create_task(self._run(), name=f"hub {self._channel}")
        return self

    async def __aexit__(self, *_: object) -> None:
        await self.close()

    @contextlib.asynccontextmanager
    async def subscribe(self, topic: str) -> AsyncIterator[Subscription]:
        """Subscribe to ``topic`` for the block. Costs no connection and no statement."""
        if self._closed or self._task is None:
            raise HubClosed("the hub is not open")
        subscription = Subscription(_checked(topic), self._poll_seconds)
        self._subscriptions.setdefault(topic, set()).add(subscription)
        try:
            yield subscription
        finally:
            others = self._subscriptions[topic]
            others.discard(subscription)
            if not others:
                del self._subscriptions[topic]

    async def close(self) -> None:
        """Close the connection and end the wait of every subscriber. Can be called twice."""
        self._closed = True
        task = self._task
        if task is not None and not task.done():
            task.cancel()
            await asyncio.wait([task])
        for subscriptions in self._subscriptions.values():
            for subscription in subscriptions:
                subscription._close()

    async def _run(self) -> None:
        pause = self._first_pause
        while True:
            try:
                connection = await self._connect()
                try:
                    await connection.set_autocommit(True)
                    await connection.execute(
                        sql.SQL("LISTEN {}").format(sql.Identifier(self._channel))
                    )
                    # Only now can no change be missed, so this is the moment to look again.
                    self.listening, pause = True, self._first_pause
                    for topic in self._subscriptions:
                        self._wake(topic, "reconnect")
                    while True:
                        async for heard in connection.notifies(timeout=self._check_seconds):
                            self._wake(heard.payload, "signal")
                        async with asyncio.timeout(self._answer_seconds):
                            await connection.execute("SELECT 1")
                finally:
                    self.listening = False
                    await connection.close()
            except Exception as error:  # whatever it was, the hub must go on trying
                self.last_error = error
            await self._sleep(pause)
            pause = min(pause * 2, self._longest_pause)

    def _wake(self, topic: str, reason: str) -> None:
        # Setting a flag takes no time and waits for nobody, however slow a subscriber is.
        for subscription in self._subscriptions.get(topic, ()):
            subscription._wake(reason)
