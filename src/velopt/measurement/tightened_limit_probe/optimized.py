"""Find out whether a safety limit has room to spare, by running with a much tighter one.

A limit ends whatever is silent for too long: an idle transaction, a worker without a heartbeat. To
choose it, somebody looks now and then how long the silences are and sees the common ones; the
longest one falls between two looks, until the limit kills good work. Turn it round: put the limit
far below the planned value and run the real load. If it never fires, no silence came near the
planned value. Then break the rule once on purpose: if it does not fire then either, it is not
connected to anything, and its silence proved nothing.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass


@dataclass(frozen=True)
class MarginVerdict:
    """``proven``: ``True`` if the planned limit has room, ``False`` if not, ``None`` if unknown.

    ``fired`` and ``forced`` count how often the tight limit fired under the load and in the
    violation on purpose. ``seconds`` is how long the load ran.
    """

    proven: bool | None
    planned: float
    tightened: float
    fired: int
    forced: int
    seconds: float
    reason: str


def margin_probe(
    load: Callable[[float], int],
    violate: Callable[[float], int],
    *,
    planned: float,
    factor: float = 10.0,
    min_seconds: float | None = None,
    clock: Callable[[], float] = time.monotonic,
) -> MarginVerdict:
    """Test the limit ``planned``, in seconds, by one that is ``factor`` times tighter.

    ``load(limit)`` runs the usual work with this limit in force and returns how often it fired.
    ``violate(limit)`` breaks it on purpose, once, and returns the same; both use the mechanism
    that will be used later, not a copy of it. ``min_seconds`` is how long the load has to run
    to count, by default ten times the tight limit.

    Both parts always run, first the load, and both are needed for a verdict. Their errors are
    passed on. Raises ``ValueError`` for impossible limits.
    """
    if not planned > 0 or not factor > 1:
        raise ValueError("planned must be above 0 and factor above 1")
    tightened = planned / factor
    needed = 10 * tightened if min_seconds is None else min_seconds
    start = clock()
    fired = load(tightened)
    seconds = clock() - start
    start = clock()
    forced = violate(tightened)
    violation = clock() - start

    proven: bool | None = None
    if fired < 0 or forced < 0:
        raise ValueError("a limit cannot fire less than zero times")
    if violation <= tightened:
        reason = f"the violation took {violation:.3g} s, which {tightened:.3g} s allow"
    elif forced == 0:
        reason = "the limit did not fire when it was broken on purpose: it is not in force"
    elif fired:
        proven = False
        reason = f"fired {fired} times at {tightened:.3g} s: silences come within {factor:g} times"
    elif seconds < needed:
        reason = f"the load ran for {seconds:.3g} s only, {needed:.3g} s are needed"
    else:
        proven = True
        reason = f"no silence reached {tightened:.3g} s; {planned:.3g} s are {factor:g} times that"
    return MarginVerdict(proven, planned, tightened, fired, forced, seconds, reason)
