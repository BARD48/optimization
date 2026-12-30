"""The usual way: the service is started with the application and stays until the end."""

from __future__ import annotations

import asyncio
import socket
import subprocess
from collections.abc import Callable, Sequence
from typing import Any


class AlwaysOn:
    """Runs ``command(port)`` for the length of an ``async with`` block."""

    def __init__(self, command: Callable[[int], Sequence[str]], **options: Any) -> None:
        self._command, self._options = command, options

    @property
    def running(self) -> bool:
        return self._child.poll() is None

    def _launch(self) -> None:
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            self.port = int(probe.getsockname()[1])
        self._child = subprocess.Popen(list(self._command(self.port)), **self._options)

    async def __aenter__(self) -> AlwaysOn:
        self._launch()
        while True:
            try:
                async with asyncio.timeout(0.2):
                    _, writer = await asyncio.open_connection("127.0.0.1", self.port)
            except OSError:
                await asyncio.sleep(0.02)
            else:
                writer.close()
                await writer.wait_closed()
                return self

    async def __aexit__(self, *error: object) -> None:
        self._child.kill()
        self._child.wait()
