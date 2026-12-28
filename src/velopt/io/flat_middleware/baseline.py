"""The usual way: every layer takes the response as an object, from a task and a queue of its own.

This is how a layer looks when it is written as ``response = await call_next(request)``: the
application has to run beside the layer, so that the layer can hold its response and pass it on.
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable

from velopt.io.flat_middleware.optimized import (
    App,
    Message,
    Receive,
    ResponseLayer,
    Scope,
    Send,
)


def wrap_with_tasks(app: App, *layers: Callable[[Scope], ResponseLayer]) -> App:
    """The same layers in the same order, the outermost first."""
    for make in reversed(layers):
        app = _one(app, make)
    return app


def _one(app: App, make: Callable[[Scope], ResponseLayer]) -> App:
    async def wrapped(scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            return await app(scope, receive, send)
        layer = make(scope)
        queue: asyncio.Queue[Message | None] = asyncio.Queue()

        async def watched_receive() -> Message:
            message = await receive()
            layer.received(message)
            return message

        async def hand_over(message: Message) -> None:
            """Wait until the layer has passed the message on, so that nothing piles up."""
            queue.put_nowait(message)
            await queue.join()

        async def run() -> None:
            try:
                await app(scope, watched_receive, hand_over)
            finally:
                queue.put_nowait(None)

        task = asyncio.create_task(run())
        try:
            while (message := await queue.get()) is not None:
                if message["type"] == "http.response.start":
                    headers = layer.start(message["status"], list(message.get("headers", ())))
                    message = {**message, "headers": headers}
                elif message["type"] == "http.response.body":
                    layer.body(message.get("body", b""))
                await send(message)
                queue.task_done()
            await task
        except BaseException as error:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
            layer.end(error)
            raise
        return layer.end(None)

    return wrapped
