"""Forward a checked JSON body without writing it again."""

from velopt.serialization.pass_through.optimized import forward_body

__all__ = ["forward_body"]
