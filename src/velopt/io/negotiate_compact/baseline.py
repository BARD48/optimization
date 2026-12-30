"""The usual way: take the default answer, then convert it and cut it down to what is needed."""

from __future__ import annotations

from collections.abc import Callable
from typing import TypeVar

from velopt.io.negotiate_compact.optimized import (
    Answer,
    AnswerForm,
    CompactAnswer,
    WrongAnswer,
)

T = TypeVar("T")


def fetch_plain(send: Callable[[str], Answer], plain: AnswerForm[T]) -> CompactAnswer[T]:
    """Ask without a wish and decode what comes. All the converting happens here."""
    answer = send("*/*")
    if answer.status != 200:
        raise WrongAnswer(f"status {answer.status}")
    return CompactAnswer(plain.decode(answer.body), False, len(answer.body), 1)
