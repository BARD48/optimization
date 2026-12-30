"""The usual way: read the body, then look at who sent it."""

from __future__ import annotations

from velopt.io.identity_before_body.optimized import App, Identify, Receive, Scope, Send


def read_then_check(app: App, *, identify: Identify, max_body: int) -> App:
    """Same answers for well-formed requests; every body is held in memory first."""

    async def checked(scope: Scope, receive: Receive, send: Send) -> None:
        body = bytearray()
        while True:
            message = await receive()
            body += message.get("body", b"")
            if not message.get("more_body"):
                break
        headers = {k.decode().lower(): v.decode() for k, v in scope.get("headers", ())}
        status = identify(headers)
        if status is None and len(body) > max_body:
            status = 413
        if status is None:

            async def replay() -> dict[str, object]:
                return {"type": "http.request", "body": bytes(body), "more_body": False}

            return await app(scope, replay, send)
        await send({"type": "http.response.start", "status": status, "headers": []})
        await send({"type": "http.response.body", "body": b""})
        return None

    return checked
