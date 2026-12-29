"""Moving bytes: files, sockets, streams and requests."""

from typing import TYPE_CHECKING

from velopt._lazy import exports

if TYPE_CHECKING:
    from velopt.io.adaptive_poll import Poller as Poller
    from velopt.io.adaptive_poll import PollSchedule as PollSchedule
    from velopt.io.bounded_download import Download as Download
    from velopt.io.bounded_download import DownloadError as DownloadError
    from velopt.io.bounded_download import DownloadTimeout as DownloadTimeout
    from velopt.io.bounded_download import DownloadTooLarge as DownloadTooLarge
    from velopt.io.bounded_download import download as download
    from velopt.io.build_context import ContextReport as ContextReport
    from velopt.io.build_context import IgnoreRules as IgnoreRules
    from velopt.io.build_context import context_report as context_report
    from velopt.io.cheap_then_full import Escalated as Escalated
    from velopt.io.cheap_then_full import EscalatingFetcher as EscalatingFetcher
    from velopt.io.cheap_then_full import site_of as site_of
    from velopt.io.chunked_copy import CopyResult as CopyResult
    from velopt.io.chunked_copy import Readable as Readable
    from velopt.io.chunked_copy import StreamTooLarge as StreamTooLarge
    from velopt.io.chunked_copy import copy_stream as copy_stream
    from velopt.io.client_reuse import ConnectionPool as ConnectionPool
    from velopt.io.client_reuse import PoolResponse as PoolResponse
    from velopt.io.client_reuse import PoolTimeout as PoolTimeout
    from velopt.io.close_cut_stream import closing_stream as closing_stream
    from velopt.io.coalesced_writes import WriteCoalescer as WriteCoalescer
    from velopt.io.conditional_fetch import ConditionalFetcher as ConditionalFetcher
    from velopt.io.conditional_fetch import Fetched as Fetched
    from velopt.io.conditional_fetch import FetchError as FetchError
    from velopt.io.conditional_fetch import HttpAnswer as HttpAnswer
    from velopt.io.decide_before_download import Candidate as Candidate
    from velopt.io.decide_before_download import Selector as Selector
    from velopt.io.direct_transfer import Grant as Grant
    from velopt.io.direct_transfer import LinkRefused as LinkRefused
    from velopt.io.direct_transfer import check_link as check_link
    from velopt.io.direct_transfer import sign_link as sign_link
    from velopt.io.duplicate_addresses import Learned as Learned
    from velopt.io.duplicate_addresses import PatternWatch as PatternWatch
    from velopt.io.duplicate_addresses import canonical as canonical
    from velopt.io.duplicate_addresses import fetch_distinct as fetch_distinct
    from velopt.io.event_stream import Event as Event
    from velopt.io.event_stream import EventStreamParser as EventStreamParser
    from velopt.io.event_stream import EventTooLarge as EventTooLarge
    from velopt.io.flat_middleware import ResponseLayer as ResponseLayer
    from velopt.io.flat_middleware import wrap_responses as wrap_responses
    from velopt.io.hold_back import ForbiddenText as ForbiddenText
    from velopt.io.hold_back import HoldBack as HoldBack
    from velopt.io.identity_before_body import BodyRejected as BodyRejected
    from velopt.io.identity_before_body import head_gate as head_gate
    from velopt.io.idle_before_peer import IdleLimit as IdleLimit
    from velopt.io.idle_before_peer import SteadyConnection as SteadyConnection
    from velopt.io.idle_before_peer import announced_timeout as announced_timeout
    from velopt.io.immutable_assets import AssetBuild as AssetBuild
    from velopt.io.immutable_assets import AssetError as AssetError
    from velopt.io.immutable_assets import cache_headers as cache_headers
    from velopt.io.immutable_assets import fingerprint_tree as fingerprint_tree
    from velopt.io.inline_operations import Computed as Computed
    from velopt.io.inline_operations import InlineOperations as InlineOperations
    from velopt.io.inline_operations import InlineUsage as InlineUsage
    from velopt.io.inline_operations import NotComputable as NotComputable
    from velopt.io.inline_operations import arithmetic as arithmetic
    from velopt.io.layer_order import BuildStep as BuildStep
    from velopt.io.layer_order import LayerWarning as LayerWarning
    from velopt.io.layer_order import RecipeError as RecipeError
    from velopt.io.layer_order import SimulatedBuild as SimulatedBuild
    from velopt.io.layer_order import SourceChange as SourceChange
    from velopt.io.layer_order import check_layers as check_layers
    from velopt.io.layer_order import parse_recipe as parse_recipe
    from velopt.io.layer_order import simulate_builds as simulate_builds
    from velopt.io.link_unchanged import CloneError as CloneError
    from velopt.io.link_unchanged import CloneReport as CloneReport
    from velopt.io.link_unchanged import clone_tree as clone_tree
    from velopt.io.link_unchanged import replace_file as replace_file
    from velopt.io.negotiate_compact import AnswerForm as AnswerForm
    from velopt.io.negotiate_compact import CompactAnswer as CompactAnswer
    from velopt.io.negotiate_compact import WrongAnswer as WrongAnswer
    from velopt.io.negotiate_compact import fetch_compact as fetch_compact
    from velopt.io.opt_in_parts import RequestedParts as RequestedParts
    from velopt.io.opt_in_parts import UnknownPart as UnknownPart
    from velopt.io.opt_in_parts import requested_parts as requested_parts
    from velopt.io.overlap_window import CursorWindow as CursorWindow
    from velopt.io.overlap_window import OverlapCursor as OverlapCursor
    from velopt.io.paced_reveal import PacedReveal as PacedReveal
    from velopt.io.paced_reveal import boundary_at_or_before as boundary_at_or_before
    from velopt.io.parallel_members import ArchiveCancelled as ArchiveCancelled
    from velopt.io.parallel_members import ArchiveTooLarge as ArchiveTooLarge
    from velopt.io.parallel_members import write_archive as write_archive
    from velopt.io.peer_gone import answer_waiting as answer_waiting
    from velopt.io.peer_gone import peer_closed as peer_closed
    from velopt.io.protocol_session import SessionKeeper as SessionKeeper
    from velopt.io.protocol_session import SessionNotKept as SessionNotKept
    from velopt.io.protocol_session import SessionUnknown as SessionUnknown
    from velopt.io.replayable_body import BodyNotReplayable as BodyNotReplayable
    from velopt.io.replayable_body import ReadableBody as ReadableBody
    from velopt.io.replayable_body import ReplayableBody as ReplayableBody
    from velopt.io.resumable_upload import UploadBusy as UploadBusy
    from velopt.io.resumable_upload import UploadError as UploadError
    from velopt.io.resumable_upload import UploadSession as UploadSession
    from velopt.io.resumable_upload import UploadTarget as UploadTarget
    from velopt.io.resumable_upload import WrongOffset as WrongOffset
    from velopt.io.resumable_upload import resume_upload as resume_upload
    from velopt.io.resume_position import LineTooLong as LineTooLong
    from velopt.io.resume_position import PositionedReader as PositionedReader
    from velopt.io.revisit_interval import RevisitPlanner as RevisitPlanner
    from velopt.io.revisit_interval import Visit as Visit
    from velopt.io.settled_content import Settled as Settled
    from velopt.io.settled_content import wait_for_settled as wait_for_settled
    from velopt.io.skip_recompress import Relayed as Relayed
    from velopt.io.skip_recompress import RelayError as RelayError
    from velopt.io.skip_recompress import accepts_encoding as accepts_encoding
    from velopt.io.skip_recompress import relay_encoded as relay_encoded
    from velopt.io.staged_tree import DEFAULT_EXCLUDE as DEFAULT_EXCLUDE
    from velopt.io.staged_tree import LeftOut as LeftOut
    from velopt.io.staged_tree import StagedTree as StagedTree
    from velopt.io.staged_tree import StageError as StageError
    from velopt.io.staged_tree import pack_tree as pack_tree
    from velopt.io.staged_tree import tree_for as tree_for
    from velopt.io.staged_tree import unpack_tree as unpack_tree
    from velopt.io.stream_heartbeat import with_heartbeat as with_heartbeat
    from velopt.io.streamed_archive import COMPRESSED as COMPRESSED
    from velopt.io.streamed_archive import SourceChanged as SourceChanged
    from velopt.io.streamed_archive import iter_zip as iter_zip
    from velopt.io.streamed_member import Member as Member
    from velopt.io.streamed_member import Source as Source
    from velopt.io.streamed_member import SourceSizeError as SourceSizeError
    from velopt.io.streamed_member import StreamedBody as StreamedBody
    from velopt.io.streamed_member import base64_body as base64_body
    from velopt.io.streamed_member import multipart_body as multipart_body
    from velopt.io.trusted_change_list import ChangeListTrust as ChangeListTrust
    from velopt.io.windowed_fetch import Item as Item
    from velopt.io.windowed_fetch import fetch_ordered as fetch_ordered

__getattr__, __dir__, __all__ = exports(
    __name__,
    {
        "PollSchedule": "adaptive_poll",
        "Poller": "adaptive_poll",
        "Download": "bounded_download",
        "DownloadError": "bounded_download",
        "DownloadTimeout": "bounded_download",
        "DownloadTooLarge": "bounded_download",
        "download": "bounded_download",
        "ContextReport": "build_context",
        "IgnoreRules": "build_context",
        "context_report": "build_context",
        "Escalated": "cheap_then_full",
        "EscalatingFetcher": "cheap_then_full",
        "site_of": "cheap_then_full",
        "CopyResult": "chunked_copy",
        "Readable": "chunked_copy",
        "StreamTooLarge": "chunked_copy",
        "copy_stream": "chunked_copy",
        "ConnectionPool": "client_reuse",
        "PoolResponse": "client_reuse",
        "PoolTimeout": "client_reuse",
        "closing_stream": "close_cut_stream",
        "WriteCoalescer": "coalesced_writes",
        "ConditionalFetcher": "conditional_fetch",
        "FetchError": "conditional_fetch",
        "Fetched": "conditional_fetch",
        "HttpAnswer": "conditional_fetch",
        "Candidate": "decide_before_download",
        "Selector": "decide_before_download",
        "Grant": "direct_transfer",
        "LinkRefused": "direct_transfer",
        "check_link": "direct_transfer",
        "sign_link": "direct_transfer",
        "Learned": "duplicate_addresses",
        "PatternWatch": "duplicate_addresses",
        "canonical": "duplicate_addresses",
        "fetch_distinct": "duplicate_addresses",
        "Event": "event_stream",
        "EventStreamParser": "event_stream",
        "EventTooLarge": "event_stream",
        "ResponseLayer": "flat_middleware",
        "wrap_responses": "flat_middleware",
        "ForbiddenText": "hold_back",
        "HoldBack": "hold_back",
        "IdleLimit": "idle_before_peer",
        "SteadyConnection": "idle_before_peer",
        "announced_timeout": "idle_before_peer",
        "AssetBuild": "immutable_assets",
        "AssetError": "immutable_assets",
        "cache_headers": "immutable_assets",
        "fingerprint_tree": "immutable_assets",
        "BuildStep": "layer_order",
        "LayerWarning": "layer_order",
        "RecipeError": "layer_order",
        "SimulatedBuild": "layer_order",
        "SourceChange": "layer_order",
        "check_layers": "layer_order",
        "parse_recipe": "layer_order",
        "simulate_builds": "layer_order",
        "CloneError": "link_unchanged",
        "CloneReport": "link_unchanged",
        "clone_tree": "link_unchanged",
        "replace_file": "link_unchanged",
        "AnswerForm": "negotiate_compact",
        "CompactAnswer": "negotiate_compact",
        "WrongAnswer": "negotiate_compact",
        "fetch_compact": "negotiate_compact",
        "RequestedParts": "opt_in_parts",
        "UnknownPart": "opt_in_parts",
        "requested_parts": "opt_in_parts",
        "CursorWindow": "overlap_window",
        "OverlapCursor": "overlap_window",
        "ArchiveCancelled": "parallel_members",
        "ArchiveTooLarge": "parallel_members",
        "write_archive": "parallel_members",
        "answer_waiting": "peer_gone",
        "peer_closed": "peer_gone",
        "SessionKeeper": "protocol_session",
        "SessionNotKept": "protocol_session",
        "SessionUnknown": "protocol_session",
        "BodyNotReplayable": "replayable_body",
        "ReadableBody": "replayable_body",
        "ReplayableBody": "replayable_body",
        "UploadBusy": "resumable_upload",
        "UploadError": "resumable_upload",
        "UploadSession": "resumable_upload",
        "UploadTarget": "resumable_upload",
        "WrongOffset": "resumable_upload",
        "resume_upload": "resumable_upload",
        "LineTooLong": "resume_position",
        "PositionedReader": "resume_position",
        "RevisitPlanner": "revisit_interval",
        "Visit": "revisit_interval",
        "RelayError": "skip_recompress",
        "Relayed": "skip_recompress",
        "accepts_encoding": "skip_recompress",
        "relay_encoded": "skip_recompress",
        "with_heartbeat": "stream_heartbeat",
        "COMPRESSED": "streamed_archive",
        "SourceChanged": "streamed_archive",
        "iter_zip": "streamed_archive",
        "ChangeListTrust": "trusted_change_list",
        "Item": "windowed_fetch",
        "fetch_ordered": "windowed_fetch",
        "BodyRejected": "identity_before_body",
        "head_gate": "identity_before_body",
        "PacedReveal": "paced_reveal",
        "boundary_at_or_before": "paced_reveal",
        "Settled": "settled_content",
        "wait_for_settled": "settled_content",
        "Member": "streamed_member",
        "Source": "streamed_member",
        "SourceSizeError": "streamed_member",
        "StreamedBody": "streamed_member",
        "base64_body": "streamed_member",
        "multipart_body": "streamed_member",
        "DEFAULT_EXCLUDE": "staged_tree",
        "LeftOut": "staged_tree",
        "StageError": "staged_tree",
        "StagedTree": "staged_tree",
        "pack_tree": "staged_tree",
        "unpack_tree": "staged_tree",
        "tree_for": "staged_tree",
        "Computed": "inline_operations",
        "InlineOperations": "inline_operations",
        "InlineUsage": "inline_operations",
        "NotComputable": "inline_operations",
        "arithmetic": "inline_operations",
    },
)
