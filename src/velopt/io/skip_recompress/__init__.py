"""Pass a compressed body on as it is when the client can read it, instead of packing it anew."""

from velopt.io.skip_recompress.optimized import Relayed, RelayError, accepts_encoding, relay_encoded

__all__ = ["RelayError", "Relayed", "accepts_encoding", "relay_encoded"]
