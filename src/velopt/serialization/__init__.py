"""Reading and writing JSON and text with less work."""

from typing import TYPE_CHECKING

from velopt._lazy import exports

if TYPE_CHECKING:
    from velopt.serialization.abandon_larger import Smallest as Smallest
    from velopt.serialization.abandon_larger import compressed as compressed
    from velopt.serialization.abandon_larger import smallest as smallest
    from velopt.serialization.ascii_shortcut import casefold_text as casefold_text
    from velopt.serialization.ascii_shortcut import search_text as search_text
    from velopt.serialization.bounded_dump import dumps_limited as dumps_limited
    from velopt.serialization.bulk_replace import fold_letters as fold_letters
    from velopt.serialization.bulk_replace import letter_folder as letter_folder
    from velopt.serialization.cheap_unit_bound import BoundVerdict as BoundVerdict
    from velopt.serialization.cheap_unit_bound import CheapBound as CheapBound
    from velopt.serialization.deterministic_numbers import format_number as format_number
    from velopt.serialization.deterministic_numbers import format_numbers as format_numbers
    from velopt.serialization.extract_field import FieldError as FieldError
    from velopt.serialization.extract_field import extract_field as extract_field
    from velopt.serialization.first_json_value import JsonSearchError as JsonSearchError
    from velopt.serialization.first_json_value import TruncatedJson as TruncatedJson
    from velopt.serialization.first_json_value import first_json_value as first_json_value
    from velopt.serialization.focused_excerpt import FocusedExcerpt as FocusedExcerpt
    from velopt.serialization.focused_excerpt import excerpt as excerpt
    from velopt.serialization.head_with_continuation import Continuations as Continuations
    from velopt.serialization.head_with_continuation import Excerpt as Excerpt
    from velopt.serialization.head_with_continuation import UnknownHandle as UnknownHandle
    from velopt.serialization.pass_through import forward_body as forward_body
    from velopt.serialization.piecewise_dump import write_json_array as write_json_array
    from velopt.serialization.prepared_parts import Prepared as Prepared
    from velopt.serialization.prepared_parts import join_document as join_document
    from velopt.serialization.prune_schema import ANNOTATIONS as ANNOTATIONS
    from velopt.serialization.prune_schema import prune_schema as prune_schema
    from velopt.serialization.remembered_closer import DEFAULT_PAIRS as DEFAULT_PAIRS
    from velopt.serialization.remembered_closer import Cursor as Cursor
    from velopt.serialization.remembered_closer import Pair as Pair
    from velopt.serialization.remembered_closer import Span as Span
    from velopt.serialization.remembered_closer import scan_markup as scan_markup
    from velopt.serialization.shrink_on_refusal import Passage as Passage
    from velopt.serialization.shrink_on_refusal import Shrunk as Shrunk
    from velopt.serialization.shrink_on_refusal import SizeRatio as SizeRatio
    from velopt.serialization.shrink_on_refusal import SizeRefused as SizeRefused
    from velopt.serialization.shrink_on_refusal import send_shrinking as send_shrinking
    from velopt.serialization.shrink_while_parsing import Kind as Kind
    from velopt.serialization.shrink_while_parsing import UnknownShape as UnknownShape
    from velopt.serialization.shrink_while_parsing import loads_shrunk as loads_shrunk
    from velopt.serialization.size_switched_check import LinesVerdict as LinesVerdict
    from velopt.serialization.size_switched_check import check_lines as check_lines
    from velopt.serialization.skip_numbers import loads_without_numbers as loads_without_numbers
    from velopt.serialization.splice_large_member import loads_spliced as loads_spliced
    from velopt.serialization.split_units import split_bounded as split_bounded
    from velopt.serialization.tail_reader import TailBuffer as TailBuffer
    from velopt.serialization.tail_reader import TailTooShort as TailTooShort
    from velopt.serialization.whole_items import Packed as Packed
    from velopt.serialization.whole_items import PackItem as PackItem
    from velopt.serialization.whole_items import pack_whole as pack_whole

__getattr__, __dir__, __all__ = exports(
    __name__,
    {
        "casefold_text": "ascii_shortcut",
        "search_text": "ascii_shortcut",
        "dumps_limited": "bounded_dump",
        "fold_letters": "bulk_replace",
        "letter_folder": "bulk_replace",
        "format_number": "deterministic_numbers",
        "format_numbers": "deterministic_numbers",
        "FieldError": "extract_field",
        "extract_field": "extract_field",
        "JsonSearchError": "first_json_value",
        "TruncatedJson": "first_json_value",
        "first_json_value": "first_json_value",
        "FocusedExcerpt": "focused_excerpt",
        "excerpt": "focused_excerpt",
        "forward_body": "pass_through",
        "write_json_array": "piecewise_dump",
        "Prepared": "prepared_parts",
        "join_document": "prepared_parts",
        "ANNOTATIONS": "prune_schema",
        "prune_schema": "prune_schema",
        "loads_without_numbers": "skip_numbers",
        "loads_spliced": "splice_large_member",
        "TailBuffer": "tail_reader",
        "TailTooShort": "tail_reader",
        "PackItem": "whole_items",
        "Packed": "whole_items",
        "pack_whole": "whole_items",
        "Passage": "shrink_on_refusal",
        "Shrunk": "shrink_on_refusal",
        "SizeRatio": "shrink_on_refusal",
        "SizeRefused": "shrink_on_refusal",
        "send_shrinking": "shrink_on_refusal",
        "Continuations": "head_with_continuation",
        "Excerpt": "head_with_continuation",
        "UnknownHandle": "head_with_continuation",
        "split_bounded": "split_units",
        "BoundVerdict": "cheap_unit_bound",
        "CheapBound": "cheap_unit_bound",
        "LinesVerdict": "size_switched_check",
        "check_lines": "size_switched_check",
        "DEFAULT_PAIRS": "remembered_closer",
        "Cursor": "remembered_closer",
        "Pair": "remembered_closer",
        "Span": "remembered_closer",
        "scan_markup": "remembered_closer",
        "Kind": "shrink_while_parsing",
        "UnknownShape": "shrink_while_parsing",
        "loads_shrunk": "shrink_while_parsing",
        "Smallest": "abandon_larger",
        "compressed": "abandon_larger",
        "smallest": "abandon_larger",
    },
)
