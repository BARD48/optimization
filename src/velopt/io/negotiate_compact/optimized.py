"""Ask the producer for the small form of an answer, and convert only if it does not have one.

Many producers can send a value in a compact encoding, or in the size that is needed in the end,
and send something larger when nobody asks. Asking is easy. What makes it safe is to look at what
came: a producer that does not know the wish may ignore it, and a wrong answer must not be decoded
as if it were the right one.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from email.message import Message
from typing import Generic, Protocol, TypeVar

T = TypeVar("T")


class WrongAnswer(ValueError):
    """The answer is neither the compact form nor the plain one, or it is not complete."""


class Answer(Protocol):
    @property
    def status(self) -> int: ...
    @property
    def headers(self) -> Mapping[str, str] | Message[str, str]: ...
    @property
    def body(self) -> bytes: ...


@dataclass(frozen=True)
class AnswerForm(Generic[T]):
    """One encoding of the value: its media type, and how to turn a body into the value.

    ``size`` is the exact number of bytes a right answer has, where that is known in advance. It
    is what tells a value of the wanted size from a larger one in the same encoding. Parameters in
    ``media_type``, such as ``application/x-vectors; dims=3``, must be declared by the answer too.
    ``decode`` may raise ``ValueError`` for a body that is not what its type says.
    """

    media_type: str
    decode: Callable[[bytes], T]
    size: int | None = None


@dataclass(frozen=True)
class CompactAnswer(Generic[T]):
    """``compact`` tells whether the wish was honoured, ``received`` counts all body bytes."""

    value: T
    compact: bool
    received: int
    requests: int


def fetch_compact(
    send: Callable[[str], Answer], compact: AnswerForm[T], plain: AnswerForm[T]
) -> CompactAnswer[T]:
    """Return the value, from the compact form if the producer sends it, else from the plain one.

    ``send(accept)`` makes the request with this ``Accept`` header and returns an object with
    ``status``, ``headers`` and ``body``. Both forms must lead to the same value; ``plain.decode``
    does all the converting and shrinking that ``compact`` saves.

    If the answer claims to be compact and has the wrong length or cannot be decoded, the plain
    form is asked for once more, alone. The same happens when the producer refuses the wish with
    status 406 or 415. If that does not lead to a plain answer either, :class:`WrongAnswer` is
    raised. Errors of ``send`` are passed on, and nothing is kept between calls.
    """
    both = f"{compact.media_type}, {plain.media_type};q=0.5"
    answer = send(both)
    received = len(answer.body)
    if answer.status == 200:
        if _declares(answer, compact.media_type):
            try:
                return CompactAnswer(_decode(answer, compact), True, received, 1)
            except ValueError:  # it says so, but it is not: do not trust the rest of it either
                pass
        elif _declares(answer, plain.media_type):
            return CompactAnswer(_decode(answer, plain), False, received, 1)
    elif answer.status not in (406, 415):
        raise WrongAnswer(f"status {answer.status}")
    answer = send(plain.media_type)
    received += len(answer.body)
    if answer.status != 200 or not _declares(answer, plain.media_type):
        raise WrongAnswer(f"status {answer.status}, type {_header(answer, 'content-type')!r}")
    return CompactAnswer(_decode(answer, plain), False, received, 2)


def _decode(answer: Answer, form: AnswerForm[T]) -> T:
    """The value of a body whose length is the declared one and the expected one."""
    length, declared = len(answer.body), _header(answer, "content-length")
    # With a Content-Encoding the declared length is that of the compressed bytes.
    if declared.isdecimal() and not _header(answer, "content-encoding") and int(declared) != length:
        raise WrongAnswer(f"{length} bytes came, {declared} were declared")
    if form.size is not None and length != form.size:
        raise WrongAnswer(f"{length} bytes of {form.media_type}, expected {form.size}")
    return form.decode(answer.body)


def _declares(answer: Answer, media_type: str) -> bool:
    """Same type, and each parameter that was asked for with the same value."""
    asked, given = _parsed(media_type), _parsed(_header(answer, "content-type"))
    return given[0] == asked[0] and asked[1].items() <= given[1].items()


def _parsed(media_type: str) -> tuple[str, dict[str, str]]:
    message = Message()
    message["Content-Type"] = media_type or "unknown/unknown"
    (kind, _), *parameters = message.get_params([("", "")])
    return kind.lower(), {name.lower(): value for name, value in parameters}


def _header(answer: Answer, name: str) -> str:
    return next((v for n, v in answer.headers.items() if n.lower() == name), "")
