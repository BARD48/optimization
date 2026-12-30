"""What importing a module costs in a fresh interpreter: time, memory, modules pulled in."""

from velopt.measurement.import_cost.optimized import ImportCost, import_cost

__all__ = ["ImportCost", "import_cost"]
