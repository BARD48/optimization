"""Reusing results: bounded, correct when things change, and not computed twice."""

from typing import TYPE_CHECKING

from velopt._lazy import exports

if TYPE_CHECKING:
    from velopt.caching.absent_module import optional_import as optional_import
    from velopt.caching.absent_module import remember_absent as remember_absent
    from velopt.caching.batch_reuse import compute_missing as compute_missing
    from velopt.caching.boundary_expiry import BoundaryCache as BoundaryCache
    from velopt.caching.boundary_expiry import Ends as Ends
    from velopt.caching.boundary_expiry import expires_at as expires_at
    from velopt.caching.cache_prewarm import Prewarmer as Prewarmer
    from velopt.caching.capability_probe import CapabilityMemory as CapabilityMemory
    from velopt.caching.change_stamp import StampedValue as StampedValue
    from velopt.caching.change_stamp import stamp_of as stamp_of
    from velopt.caching.changed_step_replay import Step as Step
    from velopt.caching.changed_step_replay import StepRunner as StepRunner
    from velopt.caching.compiled_cache import CompiledCache as CompiledCache
    from velopt.caching.content_store import ContentStore as ContentStore
    from velopt.caching.cost_aware_eviction import CostCache as CostCache
    from velopt.caching.dependency_validation import ChangeLog as ChangeLog
    from velopt.caching.dependency_validation import DependencyCache as DependencyCache
    from velopt.caching.distinct_requesters import AdmitAfterDistinct as AdmitAfterDistinct
    from velopt.caching.due_transitions import Transition as Transition
    from velopt.caching.due_transitions import TransitionClock as TransitionClock
    from velopt.caching.expiring_credential import CredentialError as CredentialError
    from velopt.caching.expiring_credential import Grant as Grant
    from velopt.caching.expiring_credential import Token as Token
    from velopt.caching.expiring_credential import TokenKeeper as TokenKeeper
    from velopt.caching.expiring_credential import TokenRefused as TokenRefused
    from velopt.caching.file_identity import cached_by_file as cached_by_file
    from velopt.caching.frequency_admission import FrequencyCache as FrequencyCache
    from velopt.caching.idle_refresh import IdleRefresher as IdleRefresher
    from velopt.caching.immutable_versions import VersionedCache as VersionedCache
    from velopt.caching.key_affinity_routing import AffinityRouter as AffinityRouter
    from velopt.caching.key_affinity_routing import NoReplica as NoReplica
    from velopt.caching.key_affinity_routing import Route as Route
    from velopt.caching.late_result_kept import LateResults as LateResults
    from velopt.caching.late_result_kept import WorkFailed as WorkFailed
    from velopt.caching.negative_cache import NegativeCache as NegativeCache
    from velopt.caching.old_layout_read_through import LayoutMigration as LayoutMigration
    from velopt.caching.parameter_snapping import snap as snap
    from velopt.caching.process_on_first_need import ItemState as ItemState
    from velopt.caching.process_on_first_need import ItemView as ItemView
    from velopt.caching.process_on_first_need import OnNeed as OnNeed
    from velopt.caching.progressive_catalogue import Catalogue as Catalogue
    from velopt.caching.progressive_catalogue import Lookup as Lookup
    from velopt.caching.progressive_catalogue import Option as Option
    from velopt.caching.progressive_catalogue import Selection as Selection
    from velopt.caching.proven_fresh_snapshot import ProvenSnapshot as ProvenSnapshot
    from velopt.caching.proven_fresh_snapshot import SendMarker as SendMarker
    from velopt.caching.redo_within_budget import Answer as Answer
    from velopt.caching.redo_within_budget import RuleRefresh as RuleRefresh
    from velopt.caching.release_before_rebuild import ExclusiveSnapshot as ExclusiveSnapshot
    from velopt.caching.request_memo import memo as memo
    from velopt.caching.request_memo import request_scope as request_scope
    from velopt.caching.reuse_streak_cap import ReuseChain as ReuseChain
    from velopt.caching.reuse_streak_cap import Reused as Reused
    from velopt.caching.reverse_dependencies import DependentsIndex as DependentsIndex
    from velopt.caching.reverse_dependencies import SourceLog as SourceLog
    from velopt.caching.rolling_prefix import PrefixSummary as PrefixSummary
    from velopt.caching.scoped_keys import ScopedCache as ScopedCache
    from velopt.caching.scoped_keys import scoped_key as scoped_key
    from velopt.caching.seasonal_retention import SeasonalCounts as SeasonalCounts
    from velopt.caching.selective_invalidation import RuleCache as RuleCache
    from velopt.caching.single_flight import SingleFlight as SingleFlight
    from velopt.caching.single_flight import ThreadSingleFlight as ThreadSingleFlight
    from velopt.caching.source_checked_hits import GuardedCache as GuardedCache
    from velopt.caching.source_checked_hits import SourceReads as SourceReads
    from velopt.caching.stable_fingerprint import Fingerprint as Fingerprint
    from velopt.caching.stable_fingerprint import canonical as canonical
    from velopt.caching.stable_fingerprint import check_declaration as check_declaration
    from velopt.caching.stable_part_cache import Joined as Joined
    from velopt.caching.stable_part_cache import ParityError as ParityError
    from velopt.caching.stable_part_cache import StablePartCache as StablePartCache
    from velopt.caching.stable_prefix import Part as Part
    from velopt.caching.stable_prefix import common_prefix as common_prefix
    from velopt.caching.stable_prefix import encode_parts as encode_parts
    from velopt.caching.stable_prefix import order_parts as order_parts
    from velopt.caching.stale_while_refresh import RefreshingValue as RefreshingValue
    from velopt.caching.streamed_key import digest_fields as digest_fields
    from velopt.caching.ttl_cache import TTLCache as TTLCache
    from velopt.caching.unknown_id_refresh import KeysUnavailable as KeysUnavailable
    from velopt.caching.unknown_id_refresh import RotatingKeys as RotatingKeys
    from velopt.caching.unknown_id_refresh import UnknownKey as UnknownKey
    from velopt.caching.validated_entries import ValidatedCache as ValidatedCache
    from velopt.caching.weighted_cache import WeightedCache as WeightedCache

__getattr__, __dir__, __all__ = exports(
    __name__,
    {
        "BoundaryCache": "boundary_expiry",
        "CapabilityMemory": "capability_probe",
        "CostCache": "cost_aware_eviction",
        "AdmitAfterDistinct": "distinct_requesters",
        "FrequencyCache": "frequency_admission",
        "IdleRefresher": "idle_refresh",
        "Catalogue": "progressive_catalogue",
        "ChangeLog": "dependency_validation",
        "CompiledCache": "compiled_cache",
        "ContentStore": "content_store",
        "CredentialError": "expiring_credential",
        "DependencyCache": "dependency_validation",
        "Ends": "boundary_expiry",
        "ExclusiveSnapshot": "release_before_rebuild",
        "Grant": "expiring_credential",
        "DependentsIndex": "reverse_dependencies",
        "SourceLog": "reverse_dependencies",
        "SeasonalCounts": "seasonal_retention",
        "GuardedCache": "source_checked_hits",
        "KeysUnavailable": "unknown_id_refresh",
        "LateResults": "late_result_kept",
        "LayoutMigration": "old_layout_read_through",
        "Lookup": "progressive_catalogue",
        "NegativeCache": "negative_cache",
        "Option": "progressive_catalogue",
        "Part": "stable_prefix",
        "PrefixSummary": "rolling_prefix",
        "Prewarmer": "cache_prewarm",
        "ProvenSnapshot": "proven_fresh_snapshot",
        "RefreshingValue": "stale_while_refresh",
        "RotatingKeys": "unknown_id_refresh",
        "RuleCache": "selective_invalidation",
        "ScopedCache": "scoped_keys",
        "Selection": "progressive_catalogue",
        "SendMarker": "proven_fresh_snapshot",
        "SingleFlight": "single_flight",
        "SourceReads": "source_checked_hits",
        "StampedValue": "change_stamp",
        "Step": "changed_step_replay",
        "StepRunner": "changed_step_replay",
        "TTLCache": "ttl_cache",
        "ThreadSingleFlight": "single_flight",
        "Token": "expiring_credential",
        "TokenKeeper": "expiring_credential",
        "TokenRefused": "expiring_credential",
        "Transition": "due_transitions",
        "TransitionClock": "due_transitions",
        "UnknownKey": "unknown_id_refresh",
        "ValidatedCache": "validated_entries",
        "VersionedCache": "immutable_versions",
        "WeightedCache": "weighted_cache",
        "WorkFailed": "late_result_kept",
        "cached_by_file": "file_identity",
        "common_prefix": "stable_prefix",
        "compute_missing": "batch_reuse",
        "digest_fields": "streamed_key",
        "encode_parts": "stable_prefix",
        "expires_at": "boundary_expiry",
        "memo": "request_memo",
        "optional_import": "absent_module",
        "order_parts": "stable_prefix",
        "remember_absent": "absent_module",
        "request_scope": "request_memo",
        "scoped_key": "scoped_keys",
        "snap": "parameter_snapping",
        "stamp_of": "change_stamp",
        "Joined": "stable_part_cache",
        "ParityError": "stable_part_cache",
        "StablePartCache": "stable_part_cache",
        "ItemState": "process_on_first_need",
        "ItemView": "process_on_first_need",
        "OnNeed": "process_on_first_need",
        "ReuseChain": "reuse_streak_cap",
        "Reused": "reuse_streak_cap",
        "AffinityRouter": "key_affinity_routing",
        "NoReplica": "key_affinity_routing",
        "Route": "key_affinity_routing",
        "Answer": "redo_within_budget",
        "RuleRefresh": "redo_within_budget",
        "Fingerprint": "stable_fingerprint",
        "canonical": "stable_fingerprint",
        "check_declaration": "stable_fingerprint",
    },
)
