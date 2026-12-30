"""Go on with an output that was interrupted, instead of producing it again from its beginning.

What was delivered before the interruption has been paid for. If the producer can take the
beginning of its output and write the rest, only the rest has to be produced. Two things need care:
producers like to repeat a few words at the joint, and an output that is still unfinished in the
end must not look like a finished one.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field


@dataclass(frozen=True)
class OutputPart:
    """What one call of the producer delivered, also if it was cut off in the middle.

    ``usage`` is whatever the producer counts: seconds, units, bytes. It is added up by name.
    """

    text: str
    finished: bool
    usage: Mapping[str, float] = field(default_factory=dict)


@dataclass(frozen=True)
class ContinuedOutput:
    """The joined output. Only if ``complete`` is true, ``text`` is the whole of it.

    ``usage`` covers all parts, including text that was removed at a joint. ``error`` is the
    exception that ended the last continuation, if one did.
    """

    text: str
    complete: bool
    parts: int
    usage: dict[str, float]
    error: Exception | None = None


def joint_overlap(before: str, after: str, *, shortest: int = 12, longest: int = 400) -> int:
    """How many characters at the start of ``after`` repeat the end of ``before``.

    The longest repetition of at most ``longest`` characters counts. One shorter than ``shortest``
    is taken for a coincidence and gives 0: "10" followed by "0" may well be "100".
    """
    for size in range(min(longest, len(before), len(after)), max(shortest, 1) - 1, -1):
        if before.endswith(after[:size]):
            return size
    return 0


def continue_output(
    produce: Callable[[str], OutputPart],
    *,
    can_continue: bool,
    max_continuations: int = 3,
    shortest_overlap: int = 12,
    longest_overlap: int = 400,
) -> ContinuedOutput:
    """Call ``produce("")`` and, while its output is unfinished, ``produce(text so far)``.

    ``produce`` gets the beginning that is already there and returns only what follows. It should
    catch its own interruption and return what has arrived with ``finished=False``.

    ``can_continue`` says whether the producer really goes on from a beginning. If it does not, one
    call is made and an interrupted output is returned as incomplete: a second beginning glued to
    the first would be worse than none.

    An exception of the first call is passed on, since there is nothing to save. One of a later
    call ends the attempts and is kept in ``error``, next to the text that was delivered before.
    Cancellation always passes. The function has no state and is safe in any thread.
    """
    if max_continuations < 0:
        raise ValueError("max_continuations must not be negative")
    if not 1 <= shortest_overlap <= longest_overlap:
        raise ValueError("overlaps need 1 <= shortest_overlap <= longest_overlap")
    part = produce("")
    text, parts, usage = part.text, 1, dict(part.usage)
    while not part.finished and can_continue and parts <= max_continuations:
        try:
            part = produce(text)
        except Exception as error:
            return ContinuedOutput(text, False, parts, usage, error)
        repeated = joint_overlap(
            text, part.text, shortest=shortest_overlap, longest=longest_overlap
        )
        text += part.text[repeated:]
        parts += 1
        for name, amount in part.usage.items():
            usage[name] = usage.get(name, 0) + amount
    return ContinuedOutput(text, part.finished, parts, usage)
