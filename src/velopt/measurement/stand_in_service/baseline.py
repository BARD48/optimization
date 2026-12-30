"""The usual way: a mock that gives a fixed reply at once, whatever it is asked."""

from __future__ import annotations

from velopt.measurement.stand_in_service.optimized import ServiceReply


class FixedReply:
    def __init__(self, body: bytes) -> None:
        self._body = body

    async def handle(self, body: bytes) -> ServiceReply:
        return ServiceReply(200, self._body)
