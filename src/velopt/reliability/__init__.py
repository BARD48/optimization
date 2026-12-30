"""Staying up when jobs are too big, dependencies are dead and processes are killed."""

from typing import TYPE_CHECKING

from velopt._lazy import exports

if TYPE_CHECKING:
    from velopt.reliability.accept_then_deliver import AcceptDesk as AcceptDesk
    from velopt.reliability.accept_then_deliver import Accepted as Accepted
    from velopt.reliability.accept_then_deliver import BadDelivery as BadDelivery
    from velopt.reliability.accept_then_deliver import CallView as CallView
    from velopt.reliability.accept_then_deliver import KeyMismatch as KeyMismatch
    from velopt.reliability.accept_then_deliver import allow_list as allow_list
    from velopt.reliability.accept_then_deliver import http_send as http_send
    from velopt.reliability.accept_then_deliver import sign_delivery as sign_delivery
    from velopt.reliability.accept_then_deliver import verify_delivery as verify_delivery
    from velopt.reliability.after_commit import AfterCommit as AfterCommit
    from velopt.reliability.atomic_swap import NotVerified as NotVerified
    from velopt.reliability.atomic_swap import build_and_swap as build_and_swap
    from velopt.reliability.atomic_swap import recover_swap as recover_swap
    from velopt.reliability.bounded_quarantine import Quarantine as Quarantine
    from velopt.reliability.bounded_replay import Checkpoint as Checkpoint
    from velopt.reliability.bounded_replay import FileCheckpoint as FileCheckpoint
    from velopt.reliability.bounded_replay import ReplayError as ReplayError
    from velopt.reliability.bounded_replay import ReplayReport as ReplayReport
    from velopt.reliability.bounded_replay import replay as replay
    from velopt.reliability.bounded_telemetry import TelemetryBuffer as TelemetryBuffer
    from velopt.reliability.budget_shares import Charge as Charge
    from velopt.reliability.budget_shares import SharedBudget as SharedBudget
    from velopt.reliability.budget_shares import ShareSpent as ShareSpent
    from velopt.reliability.changed_retry import KeptResult as KeptResult
    from velopt.reliability.changed_retry import retry_with_change as retry_with_change
    from velopt.reliability.changed_retry import retry_with_change_async as retry_with_change_async
    from velopt.reliability.closed_preparation import PhaseCall as PhaseCall
    from velopt.reliability.closed_preparation import PreparationOverrun as PreparationOverrun
    from velopt.reliability.closed_preparation import PreparationReport as PreparationReport
    from velopt.reliability.closed_preparation import close_preparation as close_preparation
    from velopt.reliability.compatible_rollout import SchemaGate as SchemaGate
    from velopt.reliability.compatible_rollout import SchemaTooOld as SchemaTooOld
    from velopt.reliability.compatible_rollout import SchemaUnknown as SchemaUnknown
    from velopt.reliability.continue_from_partial import ContinuedOutput as ContinuedOutput
    from velopt.reliability.continue_from_partial import OutputPart as OutputPart
    from velopt.reliability.continue_from_partial import continue_output as continue_output
    from velopt.reliability.continue_from_partial import joint_overlap as joint_overlap
    from velopt.reliability.cooldown import Breaker as Breaker
    from velopt.reliability.cooldown import CoolingDown as CoolingDown
    from velopt.reliability.dead_man_switch import ExpectedSigns as ExpectedSigns
    from velopt.reliability.dead_man_switch import SignEvent as SignEvent
    from velopt.reliability.defer_until_quota import Deferred as Deferred
    from velopt.reliability.defer_until_quota import QuotaDeferral as QuotaDeferral
    from velopt.reliability.defer_until_quota import QuotaExhausted as QuotaExhausted
    from velopt.reliability.degrade_in_order import DegradeStep as DegradeStep
    from velopt.reliability.degrade_in_order import Descent as Descent
    from velopt.reliability.degrade_in_order import Ladder as Ladder
    from velopt.reliability.degrade_in_order import NothingLeft as NothingLeft
    from velopt.reliability.degrade_in_order import RequestPart as RequestPart
    from velopt.reliability.degrade_in_order import notes_for_oldest as notes_for_oldest
    from velopt.reliability.degrade_in_order import page_largest as page_largest
    from velopt.reliability.degrade_in_order import stop_gathering as stop_gathering
    from velopt.reliability.delta_sync import Change as Change
    from velopt.reliability.delta_sync import ChangeSource as ChangeSource
    from velopt.reliability.delta_sync import CheckpointExpired as CheckpointExpired
    from velopt.reliability.delta_sync import SyncCheckpoint as SyncCheckpoint
    from velopt.reliability.delta_sync import SyncReport as SyncReport
    from velopt.reliability.delta_sync import sync_changes as sync_changes
    from velopt.reliability.deterministic_run_log import PositionGone as PositionGone
    from velopt.reliability.deterministic_run_log import ResumableLog as ResumableLog
    from velopt.reliability.deterministic_run_log import RunPart as RunPart
    from velopt.reliability.deterministic_run_log import RunWriter as RunWriter
    from velopt.reliability.deterministic_run_log import UnknownRun as UnknownRun
    from velopt.reliability.drain_without_reuse import AllRefused as AllRefused
    from velopt.reliability.drain_without_reuse import DrainingHandler as DrainingHandler
    from velopt.reliability.drain_without_reuse import DrainingServer as DrainingServer
    from velopt.reliability.drain_without_reuse import DrainReport as DrainReport
    from velopt.reliability.drain_without_reuse import ReplicaClient as ReplicaClient
    from velopt.reliability.drain_without_reuse import Reply as Reply
    from velopt.reliability.drain_without_reuse import SentButUnanswered as SentButUnanswered
    from velopt.reliability.edge_log import EdgeEvent as EdgeEvent
    from velopt.reliability.edge_log import EdgeReporter as EdgeReporter
    from velopt.reliability.fail_first_guard import Check as Check
    from velopt.reliability.fail_first_guard import CheckFailed as CheckFailed
    from velopt.reliability.fail_first_guard import Finding as Finding
    from velopt.reliability.fail_first_guard import StartupReport as StartupReport
    from velopt.reliability.fail_first_guard import check_startup as check_startup
    from velopt.reliability.fail_first_guard import exit_unless_ready as exit_unless_ready
    from velopt.reliability.first_byte_fallback import AsyncFallbackStream as AsyncFallbackStream
    from velopt.reliability.first_byte_fallback import FallbackStream as FallbackStream
    from velopt.reliability.first_byte_fallback import NoSource as NoSource
    from velopt.reliability.first_byte_fallback import stream_with_fallback as stream_with_fallback
    from velopt.reliability.first_byte_fallback import (
        stream_with_fallback_async as stream_with_fallback_async,
    )
    from velopt.reliability.first_output_budget import OutputCut as OutputCut
    from velopt.reliability.first_output_budget import first_within as first_within
    from velopt.reliability.fixed_limits import OptionRefused as OptionRefused
    from velopt.reliability.fixed_limits import fixed as fixed
    from velopt.reliability.fixed_limits import merge_options as merge_options
    from velopt.reliability.fixed_limits import only_down as only_down
    from velopt.reliability.fixed_limits import only_up as only_up
    from velopt.reliability.graceful_shutdown import Shutdown as Shutdown
    from velopt.reliability.graceful_shutdown import ShutdownReport as ShutdownReport
    from velopt.reliability.graceful_shutdown import StepReport as StepReport
    from velopt.reliability.graceful_shutdown import Stopping as Stopping
    from velopt.reliability.growing_reservations import BudgetTimeout as BudgetTimeout
    from velopt.reliability.growing_reservations import GrowingBudget as GrowingBudget
    from velopt.reliability.growing_reservations import GrowingJob as GrowingJob
    from velopt.reliability.growing_reservations import JobTooLarge as JobTooLarge
    from velopt.reliability.guarded_slots import Lease as Lease
    from velopt.reliability.guarded_slots import NotAcquired as NotAcquired
    from velopt.reliability.guarded_slots import leased as leased
    from velopt.reliability.hand_back_unread import Answer as Answer
    from velopt.reliability.hand_back_unread import Balancer as Balancer
    from velopt.reliability.hand_back_unread import HandBackHandler as HandBackHandler
    from velopt.reliability.hand_back_unread import NoReplica as NoReplica
    from velopt.reliability.hand_back_unread import OutcomeUnknown as OutcomeUnknown
    from velopt.reliability.heartbeat_file import beat as beat
    from velopt.reliability.heartbeat_file import is_alive as is_alive
    from velopt.reliability.heartbeat_file import shell_check as shell_check
    from velopt.reliability.idempotent_effects import EffectLog as EffectLog
    from velopt.reliability.idempotent_effects import EffectUnknown as EffectUnknown
    from velopt.reliability.idempotent_effects import KeyReused as KeyReused
    from velopt.reliability.independent_fallback import Choice as Choice
    from velopt.reliability.independent_fallback import NoIndependentTarget as NoIndependentTarget
    from velopt.reliability.independent_fallback import Target as Target
    from velopt.reliability.independent_fallback import call_with_fallbacks as call_with_fallbacks
    from velopt.reliability.independent_fallback import choose_fallbacks as choose_fallbacks
    from velopt.reliability.item_isolation import ItemFailure as ItemFailure
    from velopt.reliability.item_isolation import SweepReport as SweepReport
    from velopt.reliability.item_isolation import sweep as sweep
    from velopt.reliability.item_isolation import sweep_async as sweep_async
    from velopt.reliability.leased_jobs import Job as Job
    from velopt.reliability.leased_jobs import JobStatus as JobStatus
    from velopt.reliability.leased_jobs import JobStore as JobStore
    from velopt.reliability.leased_jobs import LeaseLost as LeaseLost
    from velopt.reliability.limited_child import ChildOutcome as ChildOutcome
    from velopt.reliability.limited_child import ChildResult as ChildResult
    from velopt.reliability.limited_child import run_limited as run_limited
    from velopt.reliability.local_share import LeaseStore as LeaseStore
    from velopt.reliability.local_share import SharedLease as SharedLease
    from velopt.reliability.local_share import SharedLimiter as SharedLimiter
    from velopt.reliability.local_share import SqliteLeases as SqliteLeases
    from velopt.reliability.local_share import StoreUnavailable as StoreUnavailable
    from velopt.reliability.mass_change_guard import DeletionDecision as DeletionDecision
    from velopt.reliability.mass_change_guard import DeletionPolicy as DeletionPolicy
    from velopt.reliability.mass_change_guard import guard_deletions as guard_deletions
    from velopt.reliability.memory_admission import BudgetFull as BudgetFull
    from velopt.reliability.memory_admission import MemoryBudget as MemoryBudget
    from velopt.reliability.mode_acknowledged import ModeAgreement as ModeAgreement
    from velopt.reliability.mode_acknowledged import ModeMember as ModeMember
    from velopt.reliability.mode_acknowledged import ModeReplaced as ModeReplaced
    from velopt.reliability.mode_acknowledged import ModeSwitch as ModeSwitch
    from velopt.reliability.mode_acknowledged import NotAcknowledged as NotAcknowledged
    from velopt.reliability.mode_acknowledged import OutOfTouch as OutOfTouch
    from velopt.reliability.on_demand_service import HTTP_UNAVAILABLE as HTTP_UNAVAILABLE
    from velopt.reliability.on_demand_service import OnDemandService as OnDemandService
    from velopt.reliability.on_demand_service import ServiceUnavailable as ServiceUnavailable
    from velopt.reliability.oom_victim import ExpendableLost as ExpendableLost
    from velopt.reliability.oom_victim import prefer_as_victim as prefer_as_victim
    from velopt.reliability.oom_victim import run_expendable as run_expendable
    from velopt.reliability.oom_victim import spawn_expendable as spawn_expendable
    from velopt.reliability.oom_victim import was_killed as was_killed
    from velopt.reliability.outcome_ledger import LedgerEntry as LedgerEntry
    from velopt.reliability.outcome_ledger import LedgerTotal as LedgerTotal
    from velopt.reliability.outcome_ledger import OutcomeLedger as OutcomeLedger
    from velopt.reliability.outcome_ledger import StillRunning as StillRunning
    from velopt.reliability.outcome_window import Health as Health
    from velopt.reliability.outcome_window import OutcomeWindow as OutcomeWindow
    from velopt.reliability.outcome_window import WindowState as WindowState
    from velopt.reliability.own_lease_recovery import NotHeld as NotHeld
    from velopt.reliability.own_lease_recovery import OwnedJob as OwnedJob
    from velopt.reliability.own_lease_recovery import OwnedJobs as OwnedJobs
    from velopt.reliability.own_lease_recovery import Superseded as Superseded
    from velopt.reliability.own_lease_recovery import WorkerIdentity as WorkerIdentity
    from velopt.reliability.park_for_decision import Action as Action
    from velopt.reliability.park_for_decision import DecisionError as DecisionError
    from velopt.reliability.park_for_decision import DecisionStore as DecisionStore
    from velopt.reliability.park_for_decision import DecisionView as DecisionView
    from velopt.reliability.park_for_decision import NotEntitled as NotEntitled
    from velopt.reliability.park_for_decision import NotWaiting as NotWaiting
    from velopt.reliability.park_for_decision import ParkedExpired as ParkedExpired
    from velopt.reliability.park_for_decision import ParkedRecord as ParkedRecord
    from velopt.reliability.park_for_decision import StepChanged as StepChanged
    from velopt.reliability.park_for_decision import StepFailed as StepFailed
    from velopt.reliability.persisted_limits import LearnedState as LearnedState
    from velopt.reliability.pinned_copies import Definition as Definition
    from velopt.reliability.pinned_copies import RuleChanged as RuleChanged
    from velopt.reliability.pinned_copies import RulePin as RulePin
    from velopt.reliability.precompiled_start import CompileReport as CompileReport
    from velopt.reliability.precompiled_start import compile_tree as compile_tree
    from velopt.reliability.precompiled_start import stale_bytecode as stale_bytecode
    from velopt.reliability.progress_heartbeat import JobPulse as JobPulse
    from velopt.reliability.progress_heartbeat import JobState as JobState
    from velopt.reliability.progress_heartbeat import Pulse as Pulse
    from velopt.reliability.progress_heartbeat import PulseWatch as PulseWatch
    from velopt.reliability.readiness_evidence import DependencyState as DependencyState
    from velopt.reliability.readiness_evidence import Readiness as Readiness
    from velopt.reliability.readiness_evidence import ReadinessReport as ReadinessReport
    from velopt.reliability.readiness_evidence import Saturated as Saturated
    from velopt.reliability.regex_guard import GuardedPattern as GuardedPattern
    from velopt.reliability.regex_guard import InputTooLong as InputTooLong
    from velopt.reliability.regex_guard import UnsafePattern as UnsafePattern
    from velopt.reliability.regex_guard import check_pattern as check_pattern
    from velopt.reliability.regex_guard import compile_guarded as compile_guarded
    from velopt.reliability.remember_refused import RefusalMemory as RefusalMemory
    from velopt.reliability.remember_refused import Refused as Refused
    from velopt.reliability.repeated_call_guard import Advice as Advice
    from velopt.reliability.repeated_call_guard import RepeatGuard as RepeatGuard
    from velopt.reliability.replace_despite_close_error import (
        HelperUnavailable as HelperUnavailable,
    )
    from velopt.reliability.replace_despite_close_error import RenewalFailure as RenewalFailure
    from velopt.reliability.replace_despite_close_error import RenewingHelper as RenewingHelper
    from velopt.reliability.restore_keeps_deletions import DeletionsUnknown as DeletionsUnknown
    from velopt.reliability.restore_keeps_deletions import Restored as Restored
    from velopt.reliability.restore_keeps_deletions import RestoreTable as RestoreTable
    from velopt.reliability.restore_keeps_deletions import create_deletions as create_deletions
    from velopt.reliability.restore_keeps_deletions import note_deletion as note_deletion
    from velopt.reliability.restore_keeps_deletions import restore_without as restore_without
    from velopt.reliability.restore_rehearsal import Rehearsal as Rehearsal
    from velopt.reliability.restore_rehearsal import rehearse_restore as rehearse_restore
    from velopt.reliability.restore_rehearsal import restore_backup as restore_backup
    from velopt.reliability.restore_rehearsal import write_backup as write_backup
    from velopt.reliability.resumable_steps import PlanChanged as PlanChanged
    from velopt.reliability.resumable_steps import StepLog as StepLog
    from velopt.reliability.resumable_steps import TooManyAttempts as TooManyAttempts
    from velopt.reliability.retry_by_failure_age import retry_quick_failures as retry_quick_failures
    from velopt.reliability.retry_by_failure_age import (
        retry_quick_failures_async as retry_quick_failures_async,
    )
    from velopt.reliability.retry_policy import Retry as Retry
    from velopt.reliability.retry_policy import RetryBudget as RetryBudget
    from velopt.reliability.retry_policy import Transient as Transient
    from velopt.reliability.room_check import NotEnoughSpace as NotEnoughSpace
    from velopt.reliability.room_check import Room as Room
    from velopt.reliability.room_check import require_space as require_space
    from velopt.reliability.schedule_slots import SlotClaim as SlotClaim
    from velopt.reliability.schedule_slots import SlotClaimer as SlotClaimer
    from velopt.reliability.schedule_slots import slot_at as slot_at
    from velopt.reliability.settings_snapshot import LiveSettings as LiveSettings
    from velopt.reliability.settings_snapshot import SettingsSnapshot as SettingsSnapshot
    from velopt.reliability.settings_snapshot import freeze as freeze
    from velopt.reliability.size_prediction import ExpressionError as ExpressionError
    from velopt.reliability.size_prediction import TooLarge as TooLarge
    from velopt.reliability.size_prediction import bounded_eval as bounded_eval
    from velopt.reliability.size_prediction import bounded_power as bounded_power
    from velopt.reliability.stable_spread import next_run as next_run
    from velopt.reliability.stable_spread import spread_offset as spread_offset
    from velopt.reliability.stated_coverage import Figure as Figure
    from velopt.reliability.stated_coverage import Measured as Measured
    from velopt.reliability.stated_coverage import Period as Period
    from velopt.reliability.stated_coverage import Source as Source
    from velopt.reliability.stated_coverage import Unavailable as Unavailable
    from velopt.reliability.stated_coverage import combine as combine
    from velopt.reliability.stated_coverage import common_period as common_period
    from velopt.reliability.stated_coverage import from_record as from_record
    from velopt.reliability.stated_coverage import measure as measure
    from velopt.reliability.stated_coverage import render as render
    from velopt.reliability.stated_coverage import to_record as to_record
    from velopt.reliability.supervised_loops import LoopState as LoopState
    from velopt.reliability.supervised_loops import Supervisor as Supervisor
    from velopt.reliability.unreferenced_sweep import ObjectStore as ObjectStore
    from velopt.reliability.unreferenced_sweep import RecordsUnusable as RecordsUnusable
    from velopt.reliability.unreferenced_sweep import StoredObject as StoredObject
    from velopt.reliability.unreferenced_sweep import UnreferencedReport as UnreferencedReport
    from velopt.reliability.unreferenced_sweep import sweep_unreferenced as sweep_unreferenced
    from velopt.reliability.unusable_is_not_empty import Empty as Empty
    from velopt.reliability.unusable_is_not_empty import Ok as Ok
    from velopt.reliability.unusable_is_not_empty import Outcome as Outcome
    from velopt.reliability.unusable_is_not_empty import Unusable as Unusable
    from velopt.reliability.unusable_is_not_empty import UnusableAnswer as UnusableAnswer
    from velopt.reliability.unusable_is_not_empty import interpret as interpret
    from velopt.reliability.unusable_is_not_empty import resolve as resolve
    from velopt.reliability.usable_first import StagedItem as StagedItem
    from velopt.reliability.usable_first import StagedItems as StagedItems
    from velopt.reliability.usable_first import StageReport as StageReport
    from velopt.reliability.usable_first import run_stages as run_stages
    from velopt.reliability.warmup_before_ready import Warmup as Warmup
    from velopt.reliability.warmup_before_ready import WarmupState as WarmupState
    from velopt.reliability.write_behind import WriteBehind as WriteBehind
    from velopt.reliability.write_behind import WriteBehindFull as WriteBehindFull

__getattr__, __dir__, __all__ = exports(
    __name__,
    {
        "NotEnoughSpace": "room_check",
        "Room": "room_check",
        "require_space": "room_check",
        "NotVerified": "atomic_swap",
        "build_and_swap": "atomic_swap",
        "recover_swap": "atomic_swap",
        "beat": "heartbeat_file",
        "is_alive": "heartbeat_file",
        "retry_quick_failures": "retry_by_failure_age",
        "retry_quick_failures_async": "retry_by_failure_age",
        "shell_check": "heartbeat_file",
        "LoopState": "supervised_loops",
        "Supervisor": "supervised_loops",
        "DependencyState": "readiness_evidence",
        "Readiness": "readiness_evidence",
        "ReadinessReport": "readiness_evidence",
        "Saturated": "readiness_evidence",
        "Breaker": "cooldown",
        "CoolingDown": "cooldown",
        "Retry": "retry_policy",
        "RetryBudget": "retry_policy",
        "Transient": "retry_policy",
        "ChildOutcome": "limited_child",
        "ChildResult": "limited_child",
        "run_limited": "limited_child",
        "PlanChanged": "resumable_steps",
        "StepLog": "resumable_steps",
        "TooManyAttempts": "resumable_steps",
        "EffectLog": "idempotent_effects",
        "EffectUnknown": "idempotent_effects",
        "KeyReused": "idempotent_effects",
        "Answer": "hand_back_unread",
        "Balancer": "hand_back_unread",
        "BudgetFull": "memory_admission",
        "EdgeEvent": "edge_log",
        "EdgeReporter": "edge_log",
        "ExpressionError": "size_prediction",
        "HandBackHandler": "hand_back_unread",
        "Health": "outcome_window",
        "Job": "leased_jobs",
        "JobStatus": "leased_jobs",
        "JobStore": "leased_jobs",
        "Lease": "guarded_slots",
        "LeaseLost": "leased_jobs",
        "MemoryBudget": "memory_admission",
        "NoReplica": "hand_back_unread",
        "NotAcquired": "guarded_slots",
        "OutcomeUnknown": "hand_back_unread",
        "OutcomeWindow": "outcome_window",
        "Shutdown": "graceful_shutdown",
        "ShutdownReport": "graceful_shutdown",
        "StepReport": "graceful_shutdown",
        "Stopping": "graceful_shutdown",
        "TelemetryBuffer": "bounded_telemetry",
        "TooLarge": "size_prediction",
        "WindowState": "outcome_window",
        "bounded_eval": "size_prediction",
        "bounded_power": "size_prediction",
        "leased": "guarded_slots",
        "ItemFailure": "item_isolation",
        "SweepReport": "item_isolation",
        "sweep": "item_isolation",
        "sweep_async": "item_isolation",
        "AsyncFallbackStream": "first_byte_fallback",
        "FallbackStream": "first_byte_fallback",
        "NoSource": "first_byte_fallback",
        "stream_with_fallback": "first_byte_fallback",
        "stream_with_fallback_async": "first_byte_fallback",
        "Checkpoint": "bounded_replay",
        "FileCheckpoint": "bounded_replay",
        "ReplayError": "bounded_replay",
        "ReplayReport": "bounded_replay",
        "replay": "bounded_replay",
        "Check": "fail_first_guard",
        "CheckFailed": "fail_first_guard",
        "Finding": "fail_first_guard",
        "StartupReport": "fail_first_guard",
        "check_startup": "fail_first_guard",
        "exit_unless_ready": "fail_first_guard",
        "LiveSettings": "settings_snapshot",
        "SettingsSnapshot": "settings_snapshot",
        "freeze": "settings_snapshot",
        "Empty": "unusable_is_not_empty",
        "Ok": "unusable_is_not_empty",
        "Outcome": "unusable_is_not_empty",
        "Unusable": "unusable_is_not_empty",
        "UnusableAnswer": "unusable_is_not_empty",
        "interpret": "unusable_is_not_empty",
        "resolve": "unusable_is_not_empty",
        "DeletionDecision": "mass_change_guard",
        "DeletionPolicy": "mass_change_guard",
        "guard_deletions": "mass_change_guard",
        "RefusalMemory": "remember_refused",
        "Refused": "remember_refused",
        "next_run": "stable_spread",
        "spread_offset": "stable_spread",
        "SlotClaim": "schedule_slots",
        "SlotClaimer": "schedule_slots",
        "slot_at": "schedule_slots",
        "PositionGone": "deterministic_run_log",
        "ResumableLog": "deterministic_run_log",
        "RunPart": "deterministic_run_log",
        "RunWriter": "deterministic_run_log",
        "UnknownRun": "deterministic_run_log",
        "WriteBehind": "write_behind",
        "WriteBehindFull": "write_behind",
        "AfterCommit": "after_commit",
        "Change": "delta_sync",
        "ChangeSource": "delta_sync",
        "CheckpointExpired": "delta_sync",
        "SyncCheckpoint": "delta_sync",
        "SyncReport": "delta_sync",
        "sync_changes": "delta_sync",
        "StageReport": "usable_first",
        "StagedItem": "usable_first",
        "StagedItems": "usable_first",
        "run_stages": "usable_first",
        "NotHeld": "own_lease_recovery",
        "OwnedJob": "own_lease_recovery",
        "OwnedJobs": "own_lease_recovery",
        "Superseded": "own_lease_recovery",
        "WorkerIdentity": "own_lease_recovery",
        "ContinuedOutput": "continue_from_partial",
        "OutputPart": "continue_from_partial",
        "continue_output": "continue_from_partial",
        "joint_overlap": "continue_from_partial",
        "GuardedPattern": "regex_guard",
        "InputTooLong": "regex_guard",
        "UnsafePattern": "regex_guard",
        "check_pattern": "regex_guard",
        "compile_guarded": "regex_guard",
        "LearnedState": "persisted_limits",
        "ExpendableLost": "oom_victim",
        "prefer_as_victim": "oom_victim",
        "run_expendable": "oom_victim",
        "spawn_expendable": "oom_victim",
        "was_killed": "oom_victim",
        "LeaseStore": "local_share",
        "SharedLease": "local_share",
        "SharedLimiter": "local_share",
        "SqliteLeases": "local_share",
        "StoreUnavailable": "local_share",
        "ObjectStore": "unreferenced_sweep",
        "RecordsUnusable": "unreferenced_sweep",
        "StoredObject": "unreferenced_sweep",
        "UnreferencedReport": "unreferenced_sweep",
        "sweep_unreferenced": "unreferenced_sweep",
        "HTTP_UNAVAILABLE": "on_demand_service",
        "OnDemandService": "on_demand_service",
        "ServiceUnavailable": "on_demand_service",
        "SchemaGate": "compatible_rollout",
        "SchemaTooOld": "compatible_rollout",
        "SchemaUnknown": "compatible_rollout",
        "JobPulse": "progress_heartbeat",
        "JobState": "progress_heartbeat",
        "Pulse": "progress_heartbeat",
        "PulseWatch": "progress_heartbeat",
        "Quarantine": "bounded_quarantine",
        "ExpectedSigns": "dead_man_switch",
        "SignEvent": "dead_man_switch",
        "CompileReport": "precompiled_start",
        "compile_tree": "precompiled_start",
        "stale_bytecode": "precompiled_start",
        "DegradeStep": "degrade_in_order",
        "Descent": "degrade_in_order",
        "Ladder": "degrade_in_order",
        "NothingLeft": "degrade_in_order",
        "RequestPart": "degrade_in_order",
        "notes_for_oldest": "degrade_in_order",
        "page_largest": "degrade_in_order",
        "stop_gathering": "degrade_in_order",
        "OutputCut": "first_output_budget",
        "first_within": "first_output_budget",
        "Action": "park_for_decision",
        "DecisionError": "park_for_decision",
        "DecisionStore": "park_for_decision",
        "DecisionView": "park_for_decision",
        "NotEntitled": "park_for_decision",
        "NotWaiting": "park_for_decision",
        "ParkedExpired": "park_for_decision",
        "ParkedRecord": "park_for_decision",
        "StepChanged": "park_for_decision",
        "StepFailed": "park_for_decision",
        "AcceptDesk": "accept_then_deliver",
        "Accepted": "accept_then_deliver",
        "BadDelivery": "accept_then_deliver",
        "CallView": "accept_then_deliver",
        "KeyMismatch": "accept_then_deliver",
        "allow_list": "accept_then_deliver",
        "http_send": "accept_then_deliver",
        "sign_delivery": "accept_then_deliver",
        "verify_delivery": "accept_then_deliver",
        "Warmup": "warmup_before_ready",
        "WarmupState": "warmup_before_ready",
        "Deferred": "defer_until_quota",
        "QuotaDeferral": "defer_until_quota",
        "QuotaExhausted": "defer_until_quota",
        "HelperUnavailable": "replace_despite_close_error",
        "RenewalFailure": "replace_despite_close_error",
        "RenewingHelper": "replace_despite_close_error",
        "Choice": "independent_fallback",
        "NoIndependentTarget": "independent_fallback",
        "Target": "independent_fallback",
        "call_with_fallbacks": "independent_fallback",
        "choose_fallbacks": "independent_fallback",
        "Definition": "pinned_copies",
        "RuleChanged": "pinned_copies",
        "RulePin": "pinned_copies",
        "KeptResult": "changed_retry",
        "retry_with_change": "changed_retry",
        "retry_with_change_async": "changed_retry",
        "Charge": "budget_shares",
        "ShareSpent": "budget_shares",
        "SharedBudget": "budget_shares",
        "Advice": "repeated_call_guard",
        "RepeatGuard": "repeated_call_guard",
        "Rehearsal": "restore_rehearsal",
        "rehearse_restore": "restore_rehearsal",
        "restore_backup": "restore_rehearsal",
        "write_backup": "restore_rehearsal",
        "DeletionsUnknown": "restore_keeps_deletions",
        "RestoreTable": "restore_keeps_deletions",
        "Restored": "restore_keeps_deletions",
        "create_deletions": "restore_keeps_deletions",
        "note_deletion": "restore_keeps_deletions",
        "restore_without": "restore_keeps_deletions",
        "AllRefused": "drain_without_reuse",
        "DrainReport": "drain_without_reuse",
        "DrainingHandler": "drain_without_reuse",
        "DrainingServer": "drain_without_reuse",
        "ReplicaClient": "drain_without_reuse",
        "Reply": "drain_without_reuse",
        "SentButUnanswered": "drain_without_reuse",
        "ModeAgreement": "mode_acknowledged",
        "ModeMember": "mode_acknowledged",
        "ModeReplaced": "mode_acknowledged",
        "ModeSwitch": "mode_acknowledged",
        "NotAcknowledged": "mode_acknowledged",
        "OutOfTouch": "mode_acknowledged",
        "OptionRefused": "fixed_limits",
        "fixed": "fixed_limits",
        "merge_options": "fixed_limits",
        "only_down": "fixed_limits",
        "only_up": "fixed_limits",
        "LedgerEntry": "outcome_ledger",
        "LedgerTotal": "outcome_ledger",
        "OutcomeLedger": "outcome_ledger",
        "StillRunning": "outcome_ledger",
        "PhaseCall": "closed_preparation",
        "PreparationOverrun": "closed_preparation",
        "PreparationReport": "closed_preparation",
        "close_preparation": "closed_preparation",
        "Figure": "stated_coverage",
        "Measured": "stated_coverage",
        "Period": "stated_coverage",
        "Source": "stated_coverage",
        "Unavailable": "stated_coverage",
        "combine": "stated_coverage",
        "common_period": "stated_coverage",
        "from_record": "stated_coverage",
        "measure": "stated_coverage",
        "render": "stated_coverage",
        "to_record": "stated_coverage",
        "BudgetTimeout": "growing_reservations",
        "GrowingBudget": "growing_reservations",
        "GrowingJob": "growing_reservations",
        "JobTooLarge": "growing_reservations",
    },
)
