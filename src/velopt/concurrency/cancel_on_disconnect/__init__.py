"""Stop the work for a client as soon as the client has left."""

from velopt.concurrency.cancel_on_disconnect.optimized import (
    ClientChannel,
    ClientGone,
    run_while_connected,
)

__all__ = ["ClientChannel", "ClientGone", "run_while_connected"]
