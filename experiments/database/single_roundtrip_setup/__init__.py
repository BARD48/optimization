"""Send all settings of a new PostgreSQL session in one statement."""

from experiments.database.single_roundtrip_setup.optimized import setup_session

__all__ = ["setup_session"]
