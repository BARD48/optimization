"""Python code that hands heavy inner loops to a compiled extension, and works without it."""

from typing import TYPE_CHECKING

from velopt._lazy import exports

if TYPE_CHECKING:
    from velopt.native.buffer_input import sum_of_squares as sum_of_squares
    from velopt.native.coarse_call import dot_each as dot_each
    from velopt.native.coarse_call import dot_many as dot_many
    from velopt.native.decline_to_python import NativeFirst as NativeFirst
    from velopt.native.decline_to_python import native_function as native_function
    from velopt.native.digit_runs import NumberListError as NumberListError
    from velopt.native.digit_runs import count_numbers as count_numbers
    from velopt.native.direct_png import PngError as PngError
    from velopt.native.direct_png import encode_png_native as encode_png_native
    from velopt.native.fixed_decimals import format_fixed as format_fixed
    from velopt.native.fused_vectors import VectorError as VectorError
    from velopt.native.fused_vectors import vectors_to_text as vectors_to_text
    from velopt.native.kept_lock import keep_lock as keep_lock
    from velopt.native.parallel_batches import BatchError as BatchError
    from velopt.native.parallel_batches import map_batches as map_batches
    from velopt.native.reused_outputs import CallFailed as CallFailed
    from velopt.native.reused_outputs import read_each as read_each
    from velopt.native.selective_json import FieldError as FieldError
    from velopt.native.selective_json import extract_field as extract_field
    from velopt.native.selective_json import native_available as native_available
    from velopt.native.word_scan import WordScanner as WordScanner

__getattr__, __dir__, __all__ = exports(
    __name__,
    {
        "BatchError": "parallel_batches",
        "CallFailed": "reused_outputs",
        "FieldError": "selective_json",
        "NativeFirst": "decline_to_python",
        "NumberListError": "digit_runs",
        "PngError": "direct_png",
        "VectorError": "fused_vectors",
        "WordScanner": "word_scan",
        "count_numbers": "digit_runs",
        "dot_each": "coarse_call",
        "dot_many": "coarse_call",
        "encode_png_native": "direct_png",
        "extract_field": "selective_json",
        "format_fixed": "fixed_decimals",
        "keep_lock": "kept_lock",
        "map_batches": "parallel_batches",
        "native_available": "selective_json",
        "native_function": "decline_to_python",
        "read_each": "reused_outputs",
        "sum_of_squares": "buffer_input",
        "vectors_to_text": "fused_vectors",
    },
)
