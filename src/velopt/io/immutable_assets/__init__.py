"""Names that contain a digest of the content, so that files may be cached for good."""

from velopt.io.immutable_assets.optimized import (
    AssetBuild,
    AssetError,
    cache_headers,
    fingerprint_tree,
)

__all__ = ["AssetBuild", "AssetError", "cache_headers", "fingerprint_tree"]
