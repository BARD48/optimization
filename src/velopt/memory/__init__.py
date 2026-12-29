"""Holding less, holding it for a shorter time, and knowing how much is held."""

from typing import TYPE_CHECKING

from velopt._lazy import exports

if TYPE_CHECKING:
    from velopt.memory.allocator_setup import UnsupportedAllocator as UnsupportedAllocator
    from velopt.memory.allocator_setup import allocator_environment as allocator_environment
    from velopt.memory.allocator_setup import supported as supported
    from velopt.memory.bounded_stream_stats import RunningStats as RunningStats
    from velopt.memory.buffer_pool import BufferPool as BufferPool
    from velopt.memory.compact_records import CompactRecords as CompactRecords
    from velopt.memory.compact_records import RecordError as RecordError
    from velopt.memory.digest_not_payload import SeenDigests as SeenDigests
    from velopt.memory.digest_not_payload import canonical_digest as canonical_digest
    from velopt.memory.drop_input_early import AlreadyTaken as AlreadyTaken
    from velopt.memory.drop_input_early import Handoff as Handoff
    from velopt.memory.in_place_edits import AlreadyHandedOver as AlreadyHandedOver
    from velopt.memory.in_place_edits import Owned as Owned
    from velopt.memory.in_place_edits import apply_edits as apply_edits
    from velopt.memory.lazy_bodies import BodyChanged as BodyChanged
    from velopt.memory.lazy_bodies import BodyInfo as BodyInfo
    from velopt.memory.lazy_bodies import LazyBodies as LazyBodies
    from velopt.memory.lazy_import import LazyModule as LazyModule
    from velopt.memory.lazy_import import MissingModule as MissingModule
    from velopt.memory.lazy_import import lazy_import as lazy_import
    from velopt.memory.light_registry import Plugin as Plugin
    from velopt.memory.light_registry import PluginError as PluginError
    from velopt.memory.light_registry import Registry as Registry
    from velopt.memory.light_registry import UnknownPlugin as UnknownPlugin
    from velopt.memory.mapped_spool import MappedBody as MappedBody
    from velopt.memory.mapped_spool import mapped_body as mapped_body
    from velopt.memory.newest_n import NewestN as NewestN
    from velopt.memory.overlap_scan import ScanError as ScanError
    from velopt.memory.overlap_scan import ScanLimit as ScanLimit
    from velopt.memory.overlap_scan import contains_marker as contains_marker
    from velopt.memory.overlay_view import Overlay as Overlay
    from velopt.memory.packed_pairs import PackedPostings as PackedPostings
    from velopt.memory.shared_strings import StringPool as StringPool
    from velopt.memory.single_or_many import OneOrMany as OneOrMany
    from velopt.memory.sizing import GIB as GIB
    from velopt.memory.sizing import KIB as KIB
    from velopt.memory.sizing import MIB as MIB
    from velopt.memory.sizing import CacheSplit as CacheSplit
    from velopt.memory.sizing import container_budget as container_budget
    from velopt.memory.sizing import graph_index_bytes as graph_index_bytes
    from velopt.memory.sizing import heap_target as heap_target
    from velopt.memory.sizing import page_table_bytes as page_table_bytes
    from velopt.memory.sizing import pages_for_shared_buffer as pages_for_shared_buffer
    from velopt.memory.sizing import split_cache as split_cache
    from velopt.memory.slotted_objects import Reading as Reading
    from velopt.memory.slotted_objects import slotted_fields_missing as slotted_fields_missing
    from velopt.memory.spill_to_disk import SpillBuffer as SpillBuffer
    from velopt.memory.spill_to_disk import SpillLimit as SpillLimit
    from velopt.memory.streamed_table import RowError as RowError
    from velopt.memory.streamed_table import transform_rows as transform_rows
    from velopt.memory.thin_work_items import ThinItem as ThinItem
    from velopt.memory.thin_work_items import UndeclaredField as UndeclaredField
    from velopt.memory.thin_work_items import thin as thin
    from velopt.memory.zero_copy_slices import IncompleteFrame as IncompleteFrame
    from velopt.memory.zero_copy_slices import iter_frames as iter_frames
    from velopt.memory.zero_copy_slices import iter_views as iter_views

__getattr__, __dir__, __all__ = exports(
    __name__,
    {
        "UnsupportedAllocator": "allocator_setup",
        "allocator_environment": "allocator_setup",
        "supported": "allocator_setup",
        "RunningStats": "bounded_stream_stats",
        "BufferPool": "buffer_pool",
        "CompactRecords": "compact_records",
        "RecordError": "compact_records",
        "canonical_digest": "digest_not_payload",
        "SeenDigests": "digest_not_payload",
        "AlreadyTaken": "drop_input_early",
        "Handoff": "drop_input_early",
        "AlreadyHandedOver": "in_place_edits",
        "apply_edits": "in_place_edits",
        "Owned": "in_place_edits",
        "BodyChanged": "lazy_bodies",
        "BodyInfo": "lazy_bodies",
        "LazyBodies": "lazy_bodies",
        "lazy_import": "lazy_import",
        "LazyModule": "lazy_import",
        "MissingModule": "lazy_import",
        "Plugin": "light_registry",
        "PluginError": "light_registry",
        "Registry": "light_registry",
        "UnknownPlugin": "light_registry",
        "NewestN": "newest_n",
        "contains_marker": "overlap_scan",
        "ScanError": "overlap_scan",
        "ScanLimit": "overlap_scan",
        "PackedPostings": "packed_pairs",
        "StringPool": "shared_strings",
        "OneOrMany": "single_or_many",
        "CacheSplit": "sizing",
        "container_budget": "sizing",
        "GIB": "sizing",
        "graph_index_bytes": "sizing",
        "heap_target": "sizing",
        "KIB": "sizing",
        "MIB": "sizing",
        "page_table_bytes": "sizing",
        "pages_for_shared_buffer": "sizing",
        "split_cache": "sizing",
        "Reading": "slotted_objects",
        "slotted_fields_missing": "slotted_objects",
        "SpillBuffer": "spill_to_disk",
        "SpillLimit": "spill_to_disk",
        "RowError": "streamed_table",
        "transform_rows": "streamed_table",
        "thin": "thin_work_items",
        "ThinItem": "thin_work_items",
        "UndeclaredField": "thin_work_items",
        "IncompleteFrame": "zero_copy_slices",
        "iter_frames": "zero_copy_slices",
        "iter_views": "zero_copy_slices",
        "Overlay": "overlay_view",
        "MappedBody": "mapped_spool",
        "mapped_body": "mapped_spool",
    },
)
