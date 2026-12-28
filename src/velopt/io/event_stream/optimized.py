"""Read server-sent events (``text/event-stream``) from chunks that end anywhere.

The network cuts a stream where it likes: inside an event, between the two bytes of a line end,
inside a letter. A reader that treats each chunk as a piece of its own loses or breaks what lies on
a border. This one keeps the state between chunks, so the events are the same for every way to cut.
"""

from __future__ import annotations

import codecs
import re
from dataclasses import dataclass

_LINE_END = re.compile(r"\r\n|\r|\n")


@dataclass(frozen=True)
class Event:
    """One message. ``id`` is the last one the stream has named so far, not always its own."""

    data: str
    type: str = "message"
    id: str = ""


class EventTooLarge(ValueError):
    """An event or a line is longer than allowed. ``events`` holds those completed before it."""

    def __init__(self, limit: int, events: list[Event]) -> None:
        super().__init__(f"an event has more than {limit} characters")
        self.events = events


class EventStreamParser:
    """Turns chunks of bytes into events, as the HTML standard describes the format.

    An event is returned by the very call that brings its closing blank line. What is left when
    the stream ends is incomplete and is dropped, as the standard asks. For a reconnect,
    ``last_id`` is what to send as ``Last-Event-ID``, and ``retry`` the pause in milliseconds the
    server wants, or ``None``. One parser per stream; not safe for threads.
    """

    def __init__(self, *, max_characters: int = 1 << 20) -> None:
        if max_characters < 1:
            raise ValueError("max_characters must be at least 1")
        self._limit = max_characters
        self._decode = codecs.getincrementaldecoder("utf-8")(errors="replace").decode
        self._at_start = True
        self._after_return = False
        self._line: list[str] = []  # the pieces of a line whose end has not come yet
        self._line_size = 0
        self._data: list[str] = []
        self._data_size = 0
        self._type = ""
        self._id = ""
        self.last_id = ""
        self.retry: int | None = None

    def feed(self, chunk: bytes) -> list[Event]:
        """Take the next bytes; return the events they complete, often none.

        Raises :class:`EventTooLarge`; the parser cannot be used after that.
        """
        text = self._decode(chunk)
        if text and self._at_start:
            self._at_start = False
            text = text.removeprefix("\ufeff")
        if text and self._after_return:
            self._after_return = False
            text = text.removeprefix("\n")  # the second half of a line end that was cut in two
        if not text:
            return []
        self._after_return = text.endswith("\r")
        events: list[Event] = []
        *complete, rest = _LINE_END.split(text)
        for piece in complete:
            self._collect(piece, events)
            line = "".join(self._line)
            self._line, self._line_size = [], 0
            if line:
                self._field(line)
            else:
                self._dispatch(events)
        self._collect(rest, events)
        return events

    def _collect(self, piece: str, events: list[Event]) -> None:
        self._line_size += len(piece)
        if self._line_size + self._data_size > self._limit:
            raise EventTooLarge(self._limit, events)
        if piece:
            self._line.append(piece)

    def _field(self, line: str) -> None:
        name, _, value = line.partition(":")  # a comment starts with a colon: its name is empty
        value = value.removeprefix(" ")
        if name == "data":
            self._data.append(value)
            self._data_size += len(value) + 1
        elif name == "event":
            self._type = value
        elif name == "id" and "\0" not in value:
            self._id = value
        elif name == "retry" and value.isascii() and value.isdigit() and len(value) < 10:
            self.retry = int(value)

    def _dispatch(self, events: list[Event]) -> None:
        self.last_id = self._id
        if self._data:
            events.append(Event("\n".join(self._data), self._type or "message", self.last_id))
        self._data, self._data_size, self._type = [], 0, ""
