"""Join many tiny writes into few, without letting any byte wait longer than a set time."""

from velopt.io.coalesced_writes.optimized import WriteCoalescer

__all__ = ["WriteCoalescer"]
