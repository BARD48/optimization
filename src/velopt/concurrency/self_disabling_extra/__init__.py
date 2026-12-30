"""An optional extra, such as a live preview, that switches itself off on a slow service."""

from velopt.concurrency.self_disabling_extra.optimized import LiveView, OptionalExtra

__all__ = ["LiveView", "OptionalExtra"]
