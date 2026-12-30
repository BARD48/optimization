"""Layers around a web application that watch a response without standing in its way.

A layer that wants to add a header or count bytes does not need the response as an object. It
needs to see the messages on their way out. So the two functions the server hands to the
application, ``receive`` and ``send``, are wrapped once for all layers. The application still runs
in the server's own task and talks to the server directly.

The interface is ASGI, ``await app(scope, receive, send)``. No framework is needed.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable, Iterable, MutableMapping
from typing import Any

Scope = MutableMapping[str, Any]
Message = MutableMapping[str, Any]
Receive = Callable[[], Awaitable[Message]]
Send = Callable[[Message], Awaitable[None]]
App = Callable[[Scope, Receive, Send], Awaitable[None]]
Headers = list[tuple[bytes, bytes]]


class ResponseLayer:
    """What one layer does for one request. Override what you need; the rest does nothing.

    A new object is made for each request, so it may keep the request's state in attributes. The
    methods are plain functions and must not block: they run between two messages.
    """

    def __init__(self, scope: Scope) -> None:
        self.scope = scope

    def received(self, message: Message) -> None:
        """Called with each message from the server: request body, or ``http.disconnect``."""
        return

    def start(self, status: int, headers: Headers) -> Headers:
        """Called before the response starts. Returns the headers to send."""
        return headers

    def body(self, data: bytes) -> None:
        """Called with each piece of the body before it is sent. The piece itself stays as it is."""
        return

    def end(self, error: BaseException | None) -> None:
        """Called once when the application has returned, failed or been cancelled."""
        return


def wrap_responses(app: App, *layers: Callable[[Scope], ResponseLayer]) -> App:
    """Return ``app`` with ``layers`` around it, the outermost first.

    A layer is a :class:`ResponseLayer` class or any function that makes one from the scope. They
    are made and see incoming messages from the outside in; ``start``, ``body`` and ``end`` run
    from the inside out, as if each layer were wrapped around the next.

    Nothing is buffered, and no task or queue is made. Whatever the application raises, including
    its cancellation, reaches the server as the same object, and an error of the server's ``send``
    reaches the application. Connections other than HTTP pass by the layers.

    An error in ``received``, ``start`` or ``body`` is raised inside the application, where it
    awaits. ``end`` is called for every layer that was made, even if another one fails there; the
    first such error is raised when the application itself did not fail, else noted on its error.
    """

    async def wrapped(scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            return await app(scope, receive, send)
        outside_in: list[ResponseLayer] = []

        async def receive_through() -> Message:
            message = await receive()
            for layer in outside_in:
                layer.received(message)
            return message

        async def send_through(message: Message) -> None:
            kind = message["type"]
            if kind == "http.response.start":
                headers = [(name, value) for name, value in message.get("headers", ())]
                for layer in reversed(outside_in):
                    headers = layer.start(message["status"], headers)
                message = {**message, "headers": headers}
            elif kind == "http.response.body":
                data = message.get("body", b"")
                for layer in reversed(outside_in):
                    layer.body(data)
            await send(message)

        try:
            for make in layers:
                outside_in.append(make(scope))
            await app(scope, receive_through, send_through)
        except BaseException as error:
            _end(reversed(outside_in), error)
            raise
        return _end(reversed(outside_in), None)

    return wrapped


def _end(layers: Iterable[ResponseLayer], failure: BaseException | None) -> None:
    first: Exception | None = None
    for layer in layers:
        try:
            layer.end(failure)
        except Exception as error:
            first = first or error
            if failure is not None:
                failure.add_note(f"{type(layer).__name__}.end also failed: {error!r}")
    if first is not None and failure is None:
        raise first
