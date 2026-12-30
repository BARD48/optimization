"""Let every run say what it measured, and refuse to compare runs that measured different things."""

from velopt.measurement.comparable_runs.optimized import (
    ManifestComparison,
    NotComparable,
    RunManifest,
    compare_manifests,
    digest_data,
)

__all__ = [
    "ManifestComparison",
    "NotComparable",
    "RunManifest",
    "compare_manifests",
    "digest_data",
]
