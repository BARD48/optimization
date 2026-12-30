"""Ask for the compact form of an answer, check what came, and convert only if necessary."""

from velopt.io.negotiate_compact.optimized import (
    AnswerForm,
    CompactAnswer,
    WrongAnswer,
    fetch_compact,
)

__all__ = ["AnswerForm", "CompactAnswer", "WrongAnswer", "fetch_compact"]
