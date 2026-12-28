"""Remove optional parts from a text with a pattern that never matches nothing.

``(?:a)?(?:b)?`` finds "a", "b" and "ab", but it also finds nothing at all, and that between any
two characters of the text. A substitution then runs once per character to replace nothing by
nothing. The pattern built here needs at least one of the parts.
"""

from __future__ import annotations

import re
import string
from collections.abc import Iterable, Sequence

#: Places where a pattern could match nothing: an empty text, and next to every ASCII character.
DEFAULT_SAMPLES = ("", string.printable)


def find_empty_matches(
    patterns: Iterable[str | re.Pattern[str]], samples: Iterable[str] = DEFAULT_SAMPLES
) -> list[str]:
    """Those of ``patterns`` that match an empty piece somewhere in ``samples``.

    A pattern in the answer certainly can match nothing. One that does so only in a context that
    no sample shows, such as ``(?=two words)``, is not found: add a sample that has it.
    """
    texts = list(samples)
    found = []
    for pattern in patterns:
        compiled = re.compile(pattern)
        if any(match.start() == match.end() for text in texts for match in compiled.finditer(text)):
            found.append(compiled.pattern)
    return found


def safe_remove_pattern(parts: Sequence[str], flags: int = 0) -> re.Pattern[str]:
    """A pattern for one or more of ``parts``, each optional, in the given order.

    It finds what ``(?:part1)?(?:part2)?...`` finds, except for empty matches. Raises
    ``ValueError`` if there are no parts, if a part can match nothing itself, or if it holds a
    capturing group; write ``(?:...)`` instead. Set flags with ``flags``, not inside a part.
    """
    if not parts:
        raise ValueError("at least one part is needed")
    for part in parts:
        if re.compile(part, flags).groups:
            raise ValueError(f"the part {part!r} has a capturing group, use (?:...)")
    empty = find_empty_matches(re.compile(part, flags) for part in parts)
    if empty:
        raise ValueError(f"the part {empty[0]!r} can match nothing")
    # Either it begins with the first part, or that is missing and it begins with the second...
    return re.compile(
        "|".join(
            f"(?:{part})" + "".join(f"(?:{later})?" for later in parts[number + 1 :])
            for number, part in enumerate(parts)
        ),
        flags,
    )
