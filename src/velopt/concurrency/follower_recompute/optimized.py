"""One computation for all who ask at the same time, safe when the first of them is cancelled."""

from __future__ import annotations

import asyncio
import functools
from collections.abc import Awaitable, Callable, Hashable
from typing import Any, TypeVar

V = TypeVar("V")


def guarded_shared(compute: Callable[..., Awaitable[V]]) -> Callable[..., Awaitable[V]]:
    """Decorate an async function so that equal calls at the same time run it once.

    The first caller computes; those that come while it does wait for its result or its error. If
    the first one is cancelled, that is its own affair: one of the waiting callers takes over and
    computes again, and the others wait for that one. For equal arguments there is never more than
    one computation at a time. Nothing is kept after it has ended.

    Arguments are positional and hashable. For one event loop at a time; it is not thread-safe.
    """
    active: dict[tuple[Hashable, ...], asyncio.Future[V]] = {}

    @functools.wraps(compute)
    async def shared(*args: Any) -> V:
        while (leader := active.get(args)) is not None:
            await asyncio.wait({leader})  # our own cancellation does not touch the leader
            if not leader.cancelled():
                return leader.result()
        # Nobody is computing. There is no await up to the call, so only one gets here.
        outcome = active[args] = asyncio.get_running_loop().create_future()
        try:
            result = await compute(*args)
        except Exception as error:
            outcome.set_exception(error)
            outcome.exception()  # looked at: there may be no follower to do it
            raise
        except BaseException:
            outcome.cancel()  # tells the followers to go on without us
            raise
        else:
            outcome.set_result(result)
            return result
        finally:
            del active[args]

    return shared
