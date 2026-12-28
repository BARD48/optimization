"""Ask the renderer for RGB instead of converting its BGR afterwards."""

from velopt.documents.native_channel_order.optimized import RgbPage, render_rgb

__all__ = ["RgbPage", "render_rgb"]
