"""Reading, rendering, checking and writing documents."""

from typing import TYPE_CHECKING

from velopt._lazy import exports

if TYPE_CHECKING:
    from velopt.documents.archive_guard import ArchiveError as ArchiveError
    from velopt.documents.archive_guard import ArchiveFacts as ArchiveFacts
    from velopt.documents.archive_guard import ArchiveLimits as ArchiveLimits
    from velopt.documents.archive_guard import check_archive as check_archive
    from velopt.documents.archive_guard import extract_archive as extract_archive
    from velopt.documents.broken_unit_stop import Broken as Broken
    from velopt.documents.broken_unit_stop import BrokenUnitGuard as BrokenUnitGuard
    from velopt.documents.broken_unit_stop import JudgedText as JudgedText
    from velopt.documents.broken_unit_stop import Limits as Limits
    from velopt.documents.broken_unit_stop import Markers as Markers
    from velopt.documents.broken_unit_stop import limits_from as limits_from
    from velopt.documents.broken_unit_stop import read_until_broken as read_until_broken
    from velopt.documents.bulk_text import page_text as page_text
    from velopt.documents.carry_facts import WriteResult as WriteResult
    from velopt.documents.carry_facts import is_unchanged as is_unchanged
    from velopt.documents.carry_facts import write_rows as write_rows
    from velopt.documents.close_handles import HandleClosed as HandleClosed
    from velopt.documents.close_handles import OpenDocument as OpenDocument
    from velopt.documents.close_handles import OpenPage as OpenPage
    from velopt.documents.close_handles import open_document as open_document
    from velopt.documents.crop_region import RegionImage as RegionImage
    from velopt.documents.crop_region import render_region as render_region
    from velopt.documents.equal_first import text_similarity as text_similarity
    from velopt.documents.incremental_blocks import BlockChecker as BlockChecker
    from velopt.documents.joined_fragments import Coverage as Coverage
    from velopt.documents.joined_fragments import Repaired as Repaired
    from velopt.documents.joined_fragments import check_coverage as check_coverage
    from velopt.documents.joined_fragments import join_fragments as join_fragments
    from velopt.documents.joined_fragments import reading_vocabulary as reading_vocabulary
    from velopt.documents.native_channel_order import RgbPage as RgbPage
    from velopt.documents.native_channel_order import render_rgb as render_rgb
    from velopt.documents.open_once import TryAgain as TryAgain
    from velopt.documents.open_once import render_with_retry as render_with_retry
    from velopt.documents.page_window import PDFIUM_LOCK as PDFIUM_LOCK
    from velopt.documents.page_window import PageImage as PageImage
    from velopt.documents.page_window import iter_pages as iter_pages
    from velopt.documents.render_on_need import ImageDecision as ImageDecision
    from velopt.documents.render_on_need import PageRead as PageRead
    from velopt.documents.render_on_need import needs_image as needs_image
    from velopt.documents.render_on_need import read_pages as read_pages
    from velopt.documents.repetition_stop import GuardedText as GuardedText
    from velopt.documents.repetition_stop import Loop as Loop
    from velopt.documents.repetition_stop import RepetitionGuard as RepetitionGuard
    from velopt.documents.repetition_stop import read_until_loop as read_until_loop
    from velopt.documents.resume_on_remainder import ResumedRun as ResumedRun
    from velopt.documents.resume_on_remainder import (
        process_with_remainder as process_with_remainder,
    )
    from velopt.documents.substring_similarity import matching_blocks as matching_blocks
    from velopt.documents.substring_similarity import similarity as similarity
    from velopt.documents.text_once import DocumentText as DocumentText
    from velopt.documents.unexplained_ink import InkRegions as InkRegions
    from velopt.documents.unexplained_ink import PageInk as PageInk
    from velopt.documents.unexplained_ink import Region as Region
    from velopt.documents.unexplained_ink import find_regions as find_regions
    from velopt.documents.unexplained_ink import find_unexplained as find_unexplained

__getattr__, __dir__, __all__ = exports(
    __name__,
    {
        "ArchiveError": "archive_guard",
        "ArchiveFacts": "archive_guard",
        "ArchiveLimits": "archive_guard",
        "BlockChecker": "incremental_blocks",
        "DocumentText": "text_once",
        "GuardedText": "repetition_stop",
        "HandleClosed": "close_handles",
        "ImageDecision": "render_on_need",
        "Loop": "repetition_stop",
        "OpenDocument": "close_handles",
        "OpenPage": "close_handles",
        "PDFIUM_LOCK": "page_window",
        "PageImage": "page_window",
        "PageRead": "render_on_need",
        "RegionImage": "crop_region",
        "RepetitionGuard": "repetition_stop",
        "ResumedRun": "resume_on_remainder",
        "RgbPage": "native_channel_order",
        "TryAgain": "open_once",
        "WriteResult": "carry_facts",
        "check_archive": "archive_guard",
        "extract_archive": "archive_guard",
        "is_unchanged": "carry_facts",
        "iter_pages": "page_window",
        "needs_image": "render_on_need",
        "open_document": "close_handles",
        "page_text": "bulk_text",
        "process_with_remainder": "resume_on_remainder",
        "read_pages": "render_on_need",
        "read_until_loop": "repetition_stop",
        "render_region": "crop_region",
        "render_rgb": "native_channel_order",
        "render_with_retry": "open_once",
        "text_similarity": "equal_first",
        "write_rows": "carry_facts",
        "Coverage": "joined_fragments",
        "Repaired": "joined_fragments",
        "check_coverage": "joined_fragments",
        "join_fragments": "joined_fragments",
        "reading_vocabulary": "joined_fragments",
        "Broken": "broken_unit_stop",
        "BrokenUnitGuard": "broken_unit_stop",
        "JudgedText": "broken_unit_stop",
        "Limits": "broken_unit_stop",
        "Markers": "broken_unit_stop",
        "limits_from": "broken_unit_stop",
        "read_until_broken": "broken_unit_stop",
        "matching_blocks": "substring_similarity",
        "similarity": "substring_similarity",
        "InkRegions": "unexplained_ink",
        "PageInk": "unexplained_ink",
        "Region": "unexplained_ink",
        "find_regions": "unexplained_ink",
        "find_unexplained": "unexplained_ink",
    },
)
