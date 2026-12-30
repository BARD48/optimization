"""Fewer rows read, fewer rows written, shorter transactions."""

from typing import TYPE_CHECKING

from velopt._lazy import exports

if TYPE_CHECKING:
    from velopt.database.batch_insert import InsertError as InsertError
    from velopt.database.batch_insert import insert_many as insert_many
    from velopt.database.batched_cursor import iter_batches as iter_batches
    from velopt.database.binary_results import UnreadableColumns as UnreadableColumns
    from velopt.database.binary_results import fetch_binary as fetch_binary
    from velopt.database.bounded_lock_wait import SchemaBusy as SchemaBusy
    from velopt.database.bounded_lock_wait import change_schema as change_schema
    from velopt.database.bulk_copy import copy_rows as copy_rows
    from velopt.database.bulk_update import Updated as Updated
    from velopt.database.bulk_update import update_many as update_many
    from velopt.database.capture_statements import Captured as Captured
    from velopt.database.capture_statements import CapturingConnection as CapturingConnection
    from velopt.database.capture_statements import PlanStep as PlanStep
    from velopt.database.capture_statements import record_statements as record_statements
    from velopt.database.checkout_check import CheckedPool as CheckedPool
    from velopt.database.choose_then_open import newest_with_details as newest_with_details
    from velopt.database.clean_return import CleanPool as CleanPool
    from velopt.database.clean_return import PoolBusy as PoolBusy
    from velopt.database.commit_visibility_mark import MarkUnusable as MarkUnusable
    from velopt.database.commit_visibility_mark import VisibilityMark as VisibilityMark
    from velopt.database.commit_visibility_mark import track_changes as track_changes
    from velopt.database.condition_not_keys import AccessCondition as AccessCondition
    from velopt.database.condition_not_keys import ParityReport as ParityReport
    from velopt.database.condition_not_keys import check_parity as check_parity
    from velopt.database.connection_budget import Budget as Budget
    from velopt.database.connection_budget import Finding as Finding
    from velopt.database.connection_budget import Use as Use
    from velopt.database.connection_budget import check_budget as check_budget
    from velopt.database.copy_pipe import Piped as Piped
    from velopt.database.copy_pipe import TablesDiffer as TablesDiffer
    from velopt.database.copy_pipe import pipe_table as pipe_table
    from velopt.database.custom_plan import run_with_plan as run_with_plan
    from velopt.database.dead_sweep import SweepingPool as SweepingPool
    from velopt.database.decide_before_read import first_disagreement as first_disagreement
    from velopt.database.decide_before_read import load_if_needed as load_if_needed
    from velopt.database.delta_counter import DeltaCounter as DeltaCounter
    from velopt.database.diff_write import Changes as Changes
    from velopt.database.diff_write import sync_children as sync_children
    from velopt.database.dirty_refresh import RefreshGate as RefreshGate
    from velopt.database.disposable_staging import StagedLoad as StagedLoad
    from velopt.database.disposable_staging import load_through_staging as load_through_staging
    from velopt.database.eligible_claim import ResourceJob as ResourceJob
    from velopt.database.eligible_claim import claim_if_free as claim_if_free
    from velopt.database.eligible_claim import create_resource_queue as create_resource_queue
    from velopt.database.eligible_claim import end_resource_job as end_resource_job
    from velopt.database.exists_not_join import parents_with_child as parents_with_child
    from velopt.database.fenced_write import LockLost as LockLost
    from velopt.database.fenced_write import fenced as fenced
    from velopt.database.force_keyed_probe import hashed_relations as hashed_relations
    from velopt.database.force_keyed_probe import probe_by_key as probe_by_key
    from velopt.database.foreign_key_index import MissingIndex as MissingIndex
    from velopt.database.foreign_key_index import (
        ensure_reference_indexes as ensure_reference_indexes,
    )
    from velopt.database.foreign_key_index import (
        missing_reference_indexes as missing_reference_indexes,
    )
    from velopt.database.full_cost_plan import FullCost as FullCost
    from velopt.database.full_cost_plan import explain_with_output as explain_with_output
    from velopt.database.group_by_key import aggregated_query as aggregated_query
    from velopt.database.group_by_key import aggregated_rows as aggregated_rows
    from velopt.database.idle_shrink import ShrinkingPool as ShrinkingPool
    from velopt.database.idle_transaction_limit import Unguarded as Unguarded
    from velopt.database.idle_transaction_limit import guard_role as guard_role
    from velopt.database.idle_transaction_limit import guard_session as guard_session
    from velopt.database.idle_transaction_limit import verify_idle_limit as verify_idle_limit
    from velopt.database.implied_condition import NotImplied as NotImplied
    from velopt.database.implied_condition import check_implied as check_implied
    from velopt.database.implied_condition import with_implied as with_implied
    from velopt.database.index_after_load import NotUnique as NotUnique
    from velopt.database.index_after_load import load_then_index as load_then_index
    from velopt.database.inverse_marker import MinorityFlag as MinorityFlag
    from velopt.database.keyset_pages import CursorError as CursorError
    from velopt.database.keyset_pages import Page as Page
    from velopt.database.keyset_pages import fetch_page as fetch_page
    from velopt.database.keyset_pages import iter_keyset as iter_keyset
    from velopt.database.late_bound_groups import GroupResolver as GroupResolver
    from velopt.database.late_bound_groups import TooManyGroups as TooManyGroups
    from velopt.database.late_bound_groups import may_see as may_see
    from velopt.database.lazy_pools import TenantPools as TenantPools
    from velopt.database.lazy_pools import TooManyPools as TooManyPools
    from velopt.database.limit_plus_one import Capped as Capped
    from velopt.database.limit_plus_one import fetch_capped as fetch_capped
    from velopt.database.lock_session import HeldLock as HeldLock
    from velopt.database.lock_session import LockSession as LockSession
    from velopt.database.lock_session import SessionLost as SessionLost
    from velopt.database.membership_probe import visible_top as visible_top
    from velopt.database.merged_feed import FeedEntry as FeedEntry
    from velopt.database.merged_feed import FeedPage as FeedPage
    from velopt.database.merged_feed import FeedSource as FeedSource
    from velopt.database.merged_feed import FeedTokenError as FeedTokenError
    from velopt.database.merged_feed import MergedFeed as MergedFeed
    from velopt.database.merged_feed import SourceUnavailable as SourceUnavailable
    from velopt.database.once_per_group import per_group_function as per_group_function
    from velopt.database.online_index import ensure_index as ensure_index
    from velopt.database.ordered_writes import in_lock_order as in_lock_order
    from velopt.database.ordered_writes import keep_last as keep_last
    from velopt.database.ordered_writes import lock_in_order as lock_in_order
    from velopt.database.ordered_writes import upsert_in_order as upsert_in_order
    from velopt.database.owner_labels import ConnectionGroup as ConnectionGroup
    from velopt.database.owner_labels import ConnectionReport as ConnectionReport
    from velopt.database.owner_labels import connections_by_owner as connections_by_owner
    from velopt.database.owner_labels import labelled_connect as labelled_connect
    from velopt.database.owner_labels import owner_label as owner_label
    from velopt.database.owner_labels import relabel as relabel
    from velopt.database.parallel_snapshot import export_tables as export_tables
    from velopt.database.parent_once import children_with_parents as children_with_parents
    from velopt.database.partial_index import NotSelective as NotSelective
    from velopt.database.partial_index import PartialIndex as PartialIndex
    from velopt.database.partial_index import ensure_partial_index as ensure_partial_index
    from velopt.database.peek_before_claim import PollingClaimer as PollingClaimer
    from velopt.database.pipelined_writes import Step as Step
    from velopt.database.pipelined_writes import WriteFailed as WriteFailed
    from velopt.database.pipelined_writes import reserve_ids as reserve_ids
    from velopt.database.pipelined_writes import write_family as write_family
    from velopt.database.policy_after_index import create_policy_search as create_policy_search
    from velopt.database.pool_busy import Busy as Busy
    from velopt.database.pool_busy import Down as Down
    from velopt.database.pool_busy import LastSuccess as LastSuccess
    from velopt.database.pool_busy import acquire_or_busy as acquire_or_busy
    from velopt.database.precompute_on_write import VersionLinks as VersionLinks
    from velopt.database.project_keys import NotSelected as NotSelected
    from velopt.database.project_keys import Projection as Projection
    from velopt.database.project_keys import select_json_keys as select_json_keys
    from velopt.database.purpose_locks import LockBusy as LockBusy
    from velopt.database.purpose_locks import lock_number as lock_number
    from velopt.database.purpose_locks import named_lock as named_lock
    from velopt.database.rank_in_database import top_per_group as top_per_group
    from velopt.database.relation_reads import ReadCounters as ReadCounters
    from velopt.database.relation_reads import ReadReport as ReadReport
    from velopt.database.relation_reads import RelationReads as RelationReads
    from velopt.database.relation_reads import read_counters as read_counters
    from velopt.database.relation_reads import read_shares as read_shares
    from velopt.database.reproducible_cap import NoUniqueKey as NoUniqueKey
    from velopt.database.reproducible_cap import stable_limit as stable_limit
    from velopt.database.role_time_limits import TimeLimitMissing as TimeLimitMissing
    from velopt.database.role_time_limits import limit_role as limit_role
    from velopt.database.role_time_limits import verify_time_limit as verify_time_limit
    from velopt.database.rollup_levels import Rollup as Rollup
    from velopt.database.rollup_levels import create_rollup as create_rollup
    from velopt.database.rollup_levels import rollup_total as rollup_total
    from velopt.database.rollup_levels import touch_parents as touch_parents
    from velopt.database.row_local_aggregation import sum_in_row as sum_in_row
    from velopt.database.rows_digest import Differences as Differences
    from velopt.database.rows_digest import RangeDigest as RangeDigest
    from velopt.database.rows_digest import compare_tables as compare_tables
    from velopt.database.rows_digest import range_starts as range_starts
    from velopt.database.rows_digest import table_digest as table_digest
    from velopt.database.savepoint_fallback import with_fallback as with_fallback
    from velopt.database.session_samples import SessionGroup as SessionGroup
    from velopt.database.session_samples import SessionReport as SessionReport
    from velopt.database.session_samples import SessionSampler as SessionSampler
    from velopt.database.session_samples import normalise as normalise
    from velopt.database.session_samples import with_statement_totals as with_statement_totals
    from velopt.database.shared_listener import HubClosed as HubClosed
    from velopt.database.shared_listener import NotificationHub as NotificationHub
    from velopt.database.shared_listener import Subscription as Subscription
    from velopt.database.shared_listener import signal as signal
    from velopt.database.shared_spacing import Slot as Slot
    from velopt.database.shared_spacing import claim_slot as claim_slot
    from velopt.database.shared_spacing import create_slots as create_slots
    from velopt.database.short_hold import HoldError as HoldError
    from velopt.database.short_hold import StepPool as StepPool
    from velopt.database.short_hold import read_wait_write as read_wait_write
    from velopt.database.side_table import SideValues as SideValues
    from velopt.database.single_snapshot_reads import read_together as read_together
    from velopt.database.skip_applied_setup import Always as Always
    from velopt.database.skip_applied_setup import Applied as Applied
    from velopt.database.skip_applied_setup import SchemaDrift as SchemaDrift
    from velopt.database.skip_applied_setup import ensure_schema as ensure_schema
    from velopt.database.skip_locked_queue import Job as Job
    from velopt.database.skip_locked_queue import claim as claim
    from velopt.database.skip_locked_queue import create_queue as create_queue
    from velopt.database.skip_locked_queue import finish_job as finish_job
    from velopt.database.skip_noop_update import update_changed as update_changed
    from velopt.database.skip_paused_groups import GroupItem as GroupItem
    from velopt.database.skip_paused_groups import claim_next_active as claim_next_active
    from velopt.database.skip_paused_groups import create_group_queue as create_group_queue
    from velopt.database.small_deletes import delete_in_batches as delete_in_batches
    from velopt.database.small_side_first import (
        parents_of_rare_children as parents_of_rare_children,
    )
    from velopt.database.split_counts import count_each as count_each
    from velopt.database.split_or import either_column as either_column
    from velopt.database.statement_setting import with_setting as with_setting
    from velopt.database.status_on_change import StatusWriter as StatusWriter
    from velopt.database.status_on_change import is_silent as is_silent
    from velopt.database.trial_in_transaction import LocksHeldWarning as LocksHeldWarning
    from velopt.database.trial_in_transaction import Trial as Trial
    from velopt.database.trial_in_transaction import TrialAbandoned as TrialAbandoned
    from velopt.database.trial_in_transaction import TrialCommitted as TrialCommitted
    from velopt.database.trial_in_transaction import TrialRefused as TrialRefused
    from velopt.database.trial_in_transaction import check_statement as check_statement
    from velopt.database.trial_in_transaction import trial_change as trial_change
    from velopt.database.unpack_once import Kind as Kind
    from velopt.database.unpack_once import unpacked_query as unpacked_query
    from velopt.database.unpack_once import unpacked_rows as unpacked_rows
    from velopt.database.unused_index import IndexFindings as IndexFindings
    from velopt.database.unused_index import IndexUsage as IndexUsage
    from velopt.database.unused_index import NoVerdict as NoVerdict
    from velopt.database.unused_index import StillUsed as StillUsed
    from velopt.database.unused_index import UnusedIndex as UnusedIndex
    from velopt.database.unused_index import drop_with_restore as drop_with_restore
    from velopt.database.unused_index import find_unused as find_unused
    from velopt.database.unused_index import read_usage as read_usage

__getattr__, __dir__, __all__ = exports(
    __name__,
    {
        "LocksHeldWarning": "trial_in_transaction",
        "Trial": "trial_in_transaction",
        "TrialAbandoned": "trial_in_transaction",
        "TrialCommitted": "trial_in_transaction",
        "TrialRefused": "trial_in_transaction",
        "check_statement": "trial_in_transaction",
        "trial_change": "trial_in_transaction",
        "GroupResolver": "late_bound_groups",
        "TooManyGroups": "late_bound_groups",
        "may_see": "late_bound_groups",
        "AccessCondition": "condition_not_keys",
        "ParityReport": "condition_not_keys",
        "check_parity": "condition_not_keys",
        "InsertError": "batch_insert",
        "insert_many": "batch_insert",
        "iter_batches": "batched_cursor",
        "newest_with_details": "choose_then_open",
        "first_disagreement": "decide_before_read",
        "load_if_needed": "decide_before_read",
        "DeltaCounter": "delta_counter",
        "Changes": "diff_write",
        "sync_children": "diff_write",
        "RefreshGate": "dirty_refresh",
        "parents_with_child": "exists_not_join",
        "MissingIndex": "foreign_key_index",
        "ensure_reference_indexes": "foreign_key_index",
        "missing_reference_indexes": "foreign_key_index",
        "NotImplied": "implied_condition",
        "check_implied": "implied_condition",
        "with_implied": "implied_condition",
        "MinorityFlag": "inverse_marker",
        "CursorError": "keyset_pages",
        "Page": "keyset_pages",
        "fetch_page": "keyset_pages",
        "iter_keyset": "keyset_pages",
        "Capped": "limit_plus_one",
        "fetch_capped": "limit_plus_one",
        "visible_top": "membership_probe",
        "per_group_function": "once_per_group",
        "children_with_parents": "parent_once",
        "NotSelective": "partial_index",
        "PartialIndex": "partial_index",
        "ensure_partial_index": "partial_index",
        "VersionLinks": "precompute_on_write",
        "NotSelected": "project_keys",
        "Projection": "project_keys",
        "select_json_keys": "project_keys",
        "top_per_group": "rank_in_database",
        "with_fallback": "savepoint_fallback",
        "SideValues": "side_table",
        "read_together": "single_snapshot_reads",
        "update_changed": "skip_noop_update",
        "delete_in_batches": "small_deletes",
        "parents_of_rare_children": "small_side_first",
        "count_each": "split_counts",
        "either_column": "split_or",
        "HoldError": "short_hold",
        "StepPool": "short_hold",
        "read_wait_write": "short_hold",
        "HeldLock": "lock_session",
        "LockSession": "lock_session",
        "SessionLost": "lock_session",
        "LockLost": "fenced_write",
        "fenced": "fenced_write",
        "SweepingPool": "dead_sweep",
        "CheckedPool": "checkout_check",
        "ShrinkingPool": "idle_shrink",
        "TenantPools": "lazy_pools",
        "TooManyPools": "lazy_pools",
        "Budget": "connection_budget",
        "Finding": "connection_budget",
        "Use": "connection_budget",
        "check_budget": "connection_budget",
        "Busy": "pool_busy",
        "Down": "pool_busy",
        "LastSuccess": "pool_busy",
        "acquire_or_busy": "pool_busy",
        "PollingClaimer": "peek_before_claim",
        "Job": "skip_locked_queue",
        "claim": "skip_locked_queue",
        "create_queue": "skip_locked_queue",
        "finish_job": "skip_locked_queue",
        "copy_rows": "bulk_copy",
        "Step": "pipelined_writes",
        "WriteFailed": "pipelined_writes",
        "reserve_ids": "pipelined_writes",
        "write_family": "pipelined_writes",
        "with_setting": "statement_setting",
        "SchemaBusy": "bounded_lock_wait",
        "change_schema": "bounded_lock_wait",
        "ensure_index": "online_index",
        "Rollup": "rollup_levels",
        "create_rollup": "rollup_levels",
        "rollup_total": "rollup_levels",
        "touch_parents": "rollup_levels",
        "create_policy_search": "policy_after_index",
        "NotUnique": "index_after_load",
        "load_then_index": "index_after_load",
        "NoUniqueKey": "reproducible_cap",
        "stable_limit": "reproducible_cap",
        "sum_in_row": "row_local_aggregation",
        "Updated": "bulk_update",
        "update_many": "bulk_update",
        "Unguarded": "idle_transaction_limit",
        "guard_role": "idle_transaction_limit",
        "guard_session": "idle_transaction_limit",
        "verify_idle_limit": "idle_transaction_limit",
        "CleanPool": "clean_return",
        "PoolBusy": "clean_return",
        "GroupItem": "skip_paused_groups",
        "claim_next_active": "skip_paused_groups",
        "create_group_queue": "skip_paused_groups",
        "ResourceJob": "eligible_claim",
        "claim_if_free": "eligible_claim",
        "create_resource_queue": "eligible_claim",
        "end_resource_job": "eligible_claim",
        "run_with_plan": "custom_plan",
        "Slot": "shared_spacing",
        "claim_slot": "shared_spacing",
        "create_slots": "shared_spacing",
        "StatusWriter": "status_on_change",
        "is_silent": "status_on_change",
        "Always": "skip_applied_setup",
        "Applied": "skip_applied_setup",
        "SchemaDrift": "skip_applied_setup",
        "ensure_schema": "skip_applied_setup",
        "export_tables": "parallel_snapshot",
        "Differences": "rows_digest",
        "RangeDigest": "rows_digest",
        "compare_tables": "rows_digest",
        "range_starts": "rows_digest",
        "table_digest": "rows_digest",
        "Captured": "capture_statements",
        "CapturingConnection": "capture_statements",
        "PlanStep": "capture_statements",
        "record_statements": "capture_statements",
        "HubClosed": "shared_listener",
        "NotificationHub": "shared_listener",
        "Subscription": "shared_listener",
        "signal": "shared_listener",
        "LockBusy": "purpose_locks",
        "lock_number": "purpose_locks",
        "named_lock": "purpose_locks",
        "Piped": "copy_pipe",
        "TablesDiffer": "copy_pipe",
        "pipe_table": "copy_pipe",
        "StagedLoad": "disposable_staging",
        "load_through_staging": "disposable_staging",
        "NoVerdict": "unused_index",
        "StillUsed": "unused_index",
        "UnusedIndex": "unused_index",
        "drop_with_restore": "unused_index",
        "find_unused": "unused_index",
        "read_usage": "unused_index",
        "IndexFindings": "unused_index",
        "IndexUsage": "unused_index",
        "hashed_relations": "force_keyed_probe",
        "probe_by_key": "force_keyed_probe",
        "MarkUnusable": "commit_visibility_mark",
        "VisibilityMark": "commit_visibility_mark",
        "track_changes": "commit_visibility_mark",
        "ReadCounters": "relation_reads",
        "ReadReport": "relation_reads",
        "RelationReads": "relation_reads",
        "read_counters": "relation_reads",
        "read_shares": "relation_reads",
        "FullCost": "full_cost_plan",
        "explain_with_output": "full_cost_plan",
        "ConnectionGroup": "owner_labels",
        "ConnectionReport": "owner_labels",
        "connections_by_owner": "owner_labels",
        "labelled_connect": "owner_labels",
        "owner_label": "owner_labels",
        "relabel": "owner_labels",
        "TimeLimitMissing": "role_time_limits",
        "limit_role": "role_time_limits",
        "verify_time_limit": "role_time_limits",
        "Kind": "unpack_once",
        "unpacked_query": "unpack_once",
        "unpacked_rows": "unpack_once",
        "UnreadableColumns": "binary_results",
        "fetch_binary": "binary_results",
        "SessionGroup": "session_samples",
        "SessionReport": "session_samples",
        "SessionSampler": "session_samples",
        "normalise": "session_samples",
        "with_statement_totals": "session_samples",
        "aggregated_query": "group_by_key",
        "aggregated_rows": "group_by_key",
        "FeedEntry": "merged_feed",
        "FeedPage": "merged_feed",
        "FeedSource": "merged_feed",
        "FeedTokenError": "merged_feed",
        "MergedFeed": "merged_feed",
        "SourceUnavailable": "merged_feed",
        "in_lock_order": "ordered_writes",
        "keep_last": "ordered_writes",
        "lock_in_order": "ordered_writes",
        "upsert_in_order": "ordered_writes",
    },
)
