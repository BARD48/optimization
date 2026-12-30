"""Read an image's size from its header and refuse it before anything is decoded."""

from velopt.imaging.check_before_decode.optimized import (
    ImageHeaderError,
    ImageInfo,
    ImageTooLarge,
    check_image,
    image_size,
)

__all__ = ["ImageHeaderError", "ImageInfo", "ImageTooLarge", "check_image", "image_size"]
