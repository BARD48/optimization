"""Download to a file with a limit on everything the other side decides."""

from velopt.io.bounded_download.optimized import (
    Download,
    DownloadError,
    DownloadTimeout,
    DownloadTooLarge,
    download,
)

__all__ = ["Download", "DownloadError", "DownloadTimeout", "DownloadTooLarge", "download"]
