"""Give up an idle connection before the server does, so that no request meets a closed one."""

from velopt.io.idle_before_peer.optimized import IdleLimit, SteadyConnection, announced_timeout

__all__ = ["IdleLimit", "SteadyConnection", "announced_timeout"]
