"""Fill a bounded message with whole items, and name the ones that did not fit."""

from velopt.serialization.whole_items.optimized import Packed, PackItem, pack_whole

__all__ = ["PackItem", "Packed", "pack_whole"]
