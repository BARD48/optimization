"""The usual way: treat every chunk as if it held whole events."""

from __future__ import annotations

from velopt.io.event_stream.optimized import Event


class ChunkParser:
    """Right as long as no chunk ends inside an event. Whatever is cut comes out in pieces."""

    def feed(self, chunk: bytes) -> list[Event]:
        events = []
        text = chunk.decode("utf-8", "replace").replace("\r\n", "\n")
        for block in text.split("\n\n"):
            data, kind, identity = [], "message", ""
            for line in block.split("\n"):
                name, _, value = line.partition(":")
                value = value.removeprefix(" ")
                if name == "data":
                    data.append(value)
                elif name == "event":
                    kind = value
                elif name == "id":
                    identity = value
            if data:
                events.append(Event("\n".join(data), kind, identity))
        return events
