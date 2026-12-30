"""Make a zip archive while it is being sent, without holding or storing it."""

from velopt.io.streamed_archive.optimized import COMPRESSED, SourceChanged, iter_zip

__all__ = ["COMPRESSED", "SourceChanged", "iter_zip"]
