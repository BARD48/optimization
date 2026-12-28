"""Queue only the fields a worker reads, not the whole objects they come from."""

from velopt.memory.thin_work_items.optimized import ThinItem, UndeclaredField, thin

__all__ = ["ThinItem", "UndeclaredField", "thin"]
