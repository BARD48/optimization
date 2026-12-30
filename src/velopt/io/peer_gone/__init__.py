"""Look whether the client is still there before starting on its request."""

from velopt.io.peer_gone.optimized import answer_waiting, peer_closed

__all__ = ["answer_waiting", "peer_closed"]
