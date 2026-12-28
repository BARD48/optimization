"""Turning pixels into files, and files into pixels."""

from typing import TYPE_CHECKING

from velopt._lazy import exports

if TYPE_CHECKING:
    from velopt.imaging.adaptive_filter import choose_row_filter as choose_row_filter
    from velopt.imaging.channel_order import swap_red_blue as swap_red_blue
    from velopt.imaging.check_before_decode import ImageHeaderError as ImageHeaderError
    from velopt.imaging.check_before_decode import ImageInfo as ImageInfo
    from velopt.imaging.check_before_decode import ImageTooLarge as ImageTooLarge
    from velopt.imaging.check_before_decode import check_image as check_image
    from velopt.imaging.check_before_decode import image_size as image_size
    from velopt.imaging.compression_level import Trial as Trial
    from velopt.imaging.compression_level import choose_level as choose_level
    from velopt.imaging.compression_level import pick_level as pick_level
    from velopt.imaging.compression_level import sample_rows as sample_rows
    from velopt.imaging.direct_png import PngError as PngError
    from velopt.imaging.direct_png import encode_png as encode_png
    from velopt.imaging.encode_pool import BoundedEncoder as BoundedEncoder
    from velopt.imaging.no_extra_optimize import save_png as save_png
    from velopt.imaging.skip_conversion import ensure_mode as ensure_mode
    from velopt.imaging.thumbnail_draft import decode_reduced as decode_reduced

__getattr__, __dir__, __all__ = exports(
    __name__,
    {
        "BoundedEncoder": "encode_pool",
        "ImageHeaderError": "check_before_decode",
        "ImageInfo": "check_before_decode",
        "ImageTooLarge": "check_before_decode",
        "PngError": "direct_png",
        "Trial": "compression_level",
        "check_image": "check_before_decode",
        "choose_level": "compression_level",
        "choose_row_filter": "adaptive_filter",
        "decode_reduced": "thumbnail_draft",
        "encode_png": "direct_png",
        "ensure_mode": "skip_conversion",
        "image_size": "check_before_decode",
        "pick_level": "compression_level",
        "sample_rows": "compression_level",
        "save_png": "no_extra_optimize",
        "swap_red_blue": "channel_order",
    },
)
