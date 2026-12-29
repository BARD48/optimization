"""Measuring without fooling yourself."""

from typing import TYPE_CHECKING

from velopt._lazy import exports
from velopt.measurement.affected_tests.optimized import affected_tests as affected_tests

# These functions are named like their technique's folder. Importing the folder later would put
# the module in the function's place, so they are bound here, after the folder has been loaded.
from velopt.measurement.cost_per_success.optimized import cost_per_success as cost_per_success
from velopt.measurement.import_cost.optimized import import_cost as import_cost
from velopt.measurement.memory_kinds.optimized import memory_kinds as memory_kinds
from velopt.measurement.noise_floor.optimized import noise_floor as noise_floor
from velopt.measurement.process_memory.optimized import process_memory as process_memory

if TYPE_CHECKING:
    from velopt.measurement.abandoned_resources import AbandonedCause as AbandonedCause
    from velopt.measurement.abandoned_resources import LeaseWatch as LeaseWatch
    from velopt.measurement.affected_tests import AffectedSelection as AffectedSelection
    from velopt.measurement.affected_tests import ImportGraph as ImportGraph
    from velopt.measurement.affected_tests import SelectionRule as SelectionRule
    from velopt.measurement.affected_tests import build_import_graph as build_import_graph
    from velopt.measurement.affected_tests import is_test_file as is_test_file
    from velopt.measurement.affected_tests import python_sources as python_sources
    from velopt.measurement.aged_session_check import AgedReport as AgedReport
    from velopt.measurement.aged_session_check import aged_vs_fresh as aged_vs_fresh
    from velopt.measurement.aged_session_check import change_point as change_point
    from velopt.measurement.allocation_failure_sweep import FailingStep as FailingStep
    from velopt.measurement.allocation_failure_sweep import StepOutcome as StepOutcome
    from velopt.measurement.allocation_failure_sweep import SweepIncomplete as SweepIncomplete
    from velopt.measurement.allocation_failure_sweep import SweepReport as SweepReport
    from velopt.measurement.allocation_failure_sweep import sweep_failures as sweep_failures
    from velopt.measurement.allocation_profile import AllocationReport as AllocationReport
    from velopt.measurement.allocation_profile import AllocationSite as AllocationSite
    from velopt.measurement.allocation_profile import allocation_report as allocation_report
    from velopt.measurement.arm_state_reset import ArmState as ArmState
    from velopt.measurement.arm_state_reset import StateDiffers as StateDiffers
    from velopt.measurement.arm_state_reset import fresh_state as fresh_state
    from velopt.measurement.arm_state_reset import state_digest as state_digest
    from velopt.measurement.at_risk_slice import GroupResult as GroupResult
    from velopt.measurement.at_risk_slice import ReferenceCase as ReferenceCase
    from velopt.measurement.at_risk_slice import SliceDecision as SliceDecision
    from velopt.measurement.at_risk_slice import SlicePlan as SlicePlan
    from velopt.measurement.at_risk_slice import found_beyond as found_beyond
    from velopt.measurement.at_risk_slice import only_found_by as only_found_by
    from velopt.measurement.at_risk_slice import plan_gate as plan_gate
    from velopt.measurement.backlog_drain import Completion as Completion
    from velopt.measurement.backlog_drain import Drain as Drain
    from velopt.measurement.backlog_drain import DrainRate as DrainRate
    from velopt.measurement.backlog_drain import drain_backlog as drain_backlog
    from velopt.measurement.backlog_drain import drain_rate as drain_rate
    from velopt.measurement.balanced_order import balanced_orders as balanced_orders
    from velopt.measurement.cache_scope_inventory import Inventory as Inventory
    from velopt.measurement.cache_scope_inventory import SharedContainer as SharedContainer
    from velopt.measurement.cache_scope_inventory import (
        find_shared_containers as find_shared_containers,
    )
    from velopt.measurement.cache_scope_inventory import read_sources as read_sources
    from velopt.measurement.cache_value_bound import CacheCeiling as CacheCeiling
    from velopt.measurement.cache_value_bound import break_even as break_even
    from velopt.measurement.cache_value_bound import cache_ceiling as cache_ceiling
    from velopt.measurement.cancellation_sweep import BaselineFailed as BaselineFailed
    from velopt.measurement.cancellation_sweep import CancellationReport as CancellationReport
    from velopt.measurement.cancellation_sweep import CancelSweepTooLong as CancelSweepTooLong
    from velopt.measurement.cancellation_sweep import LandingFailure as LandingFailure
    from velopt.measurement.cancellation_sweep import SweptRun as SweptRun
    from velopt.measurement.cancellation_sweep import Trial as Trial
    from velopt.measurement.cancellation_sweep import sweep_cancellations as sweep_cancellations
    from velopt.measurement.capped_presence import Presence as Presence
    from velopt.measurement.capped_presence import PresenceCounter as PresenceCounter
    from velopt.measurement.changed_only import ChangedComparison as ChangedComparison
    from velopt.measurement.changed_only import compare_changed as compare_changed
    from velopt.measurement.comparable_runs import ManifestComparison as ManifestComparison
    from velopt.measurement.comparable_runs import NotComparable as NotComparable
    from velopt.measurement.comparable_runs import RunManifest as RunManifest
    from velopt.measurement.comparable_runs import compare_manifests as compare_manifests
    from velopt.measurement.comparable_runs import digest_data as digest_data
    from velopt.measurement.context_across_queue import QueueSpan as QueueSpan
    from velopt.measurement.context_across_queue import QueueTrace as QueueTrace
    from velopt.measurement.context_across_queue import TraceContext as TraceContext
    from velopt.measurement.context_across_queue import parse_traceparent as parse_traceparent
    from velopt.measurement.cost_per_success import CounterReading as CounterReading
    from velopt.measurement.cost_per_success import SuccessCost as SuccessCost
    from velopt.measurement.cost_per_success import idle_rate as idle_rate
    from velopt.measurement.cpu_and_wall import Timing as Timing
    from velopt.measurement.cpu_and_wall import cpu_clock_step as cpu_clock_step
    from velopt.measurement.cpu_and_wall import loops_for as loops_for
    from velopt.measurement.cpu_and_wall import measure as measure
    from velopt.measurement.deferred_work_window import SettledCost as SettledCost
    from velopt.measurement.deferred_work_window import settled_cost as settled_cost
    from velopt.measurement.differential_test import Difference as Difference
    from velopt.measurement.differential_test import Outcome as Outcome
    from velopt.measurement.differential_test import compare_functions as compare_functions
    from velopt.measurement.direct_counters import CounterFiles as CounterFiles
    from velopt.measurement.direct_counters import CounterSample as CounterSample
    from velopt.measurement.direct_counters import counter_rates as counter_rates
    from velopt.measurement.durations_from_events import EventSpan as EventSpan
    from velopt.measurement.durations_from_events import LifeEvent as LifeEvent
    from velopt.measurement.durations_from_events import pair_events as pair_events
    from velopt.measurement.effect_counters import WorkCounter as WorkCounter
    from velopt.measurement.effect_counters import WorkMissing as WorkMissing
    from velopt.measurement.effect_counters import require_work as require_work
    from velopt.measurement.fail_closed_gate import GateDecision as GateDecision
    from velopt.measurement.fail_closed_gate import MetricLimit as MetricLimit
    from velopt.measurement.fail_closed_gate import decide as decide
    from velopt.measurement.fault_injection import Fault as Fault
    from velopt.measurement.fault_injection import FaultEffect as FaultEffect
    from velopt.measurement.fault_injection import FaultPlan as FaultPlan
    from velopt.measurement.fault_injection import HangEnded as HangEnded
    from velopt.measurement.fault_injection import PlanInvalid as PlanInvalid
    from velopt.measurement.first_loss_stage import CUT as CUT
    from velopt.measurement.first_loss_stage import DROPPED as DROPPED
    from velopt.measurement.first_loss_stage import NEVER_ENTERED as NEVER_ENTERED
    from velopt.measurement.first_loss_stage import Loss as Loss
    from velopt.measurement.first_loss_stage import LossReport as LossReport
    from velopt.measurement.first_loss_stage import SelectionCase as SelectionCase
    from velopt.measurement.first_loss_stage import SelectionStage as SelectionStage
    from velopt.measurement.first_loss_stage import first_loss as first_loss
    from velopt.measurement.free_when_off import SpanRecord as SpanRecord
    from velopt.measurement.free_when_off import Tracer as Tracer
    from velopt.measurement.fresh_process_run import FreshRun as FreshRun
    from velopt.measurement.fresh_process_run import FreshRunFailed as FreshRunFailed
    from velopt.measurement.fresh_process_run import FreshRunTimeout as FreshRunTimeout
    from velopt.measurement.fresh_process_run import run_fresh as run_fresh
    from velopt.measurement.guarded_relay import GuardedRelay as GuardedRelay
    from velopt.measurement.guarded_relay import RelayReply as RelayReply
    from velopt.measurement.guarded_relay import RelayRequest as RelayRequest
    from velopt.measurement.guarded_relay import Replay as Replay
    from velopt.measurement.guarded_relay import serve_relay as serve_relay
    from velopt.measurement.idle_attribution import IdleAttribution as IdleAttribution
    from velopt.measurement.idle_attribution import PeriodicProbe as PeriodicProbe
    from velopt.measurement.idle_attribution import attribute_idle as attribute_idle
    from velopt.measurement.idle_between_arms import StillBusy as StillBusy
    from velopt.measurement.idle_between_arms import wait_until_idle as wait_until_idle
    from velopt.measurement.idle_between_arms import wait_until_idle_async as wait_until_idle_async
    from velopt.measurement.import_cost import ImportCost as ImportCost
    from velopt.measurement.invariant_chaos import ChaosFailure as ChaosFailure
    from velopt.measurement.invariant_chaos import ChaosReport as ChaosReport
    from velopt.measurement.invariant_chaos import ChaosStep as ChaosStep
    from velopt.measurement.invariant_chaos import replay_steps as replay_steps
    from velopt.measurement.invariant_chaos import run_chaos as run_chaos
    from velopt.measurement.job_peak import JobPeak as JobPeak
    from velopt.measurement.job_peak import JobPeakBusy as JobPeakBusy
    from velopt.measurement.job_peak import MemorySource as MemorySource
    from velopt.measurement.job_peak import ProcSource as ProcSource
    from velopt.measurement.job_peak import parse_resident as parse_resident
    from velopt.measurement.kill_evidence import GroupCounters as GroupCounters
    from velopt.measurement.kill_evidence import KillEvidence as KillEvidence
    from velopt.measurement.kill_evidence import KillVerdict as KillVerdict
    from velopt.measurement.kill_evidence import cgroup_folder as cgroup_folder
    from velopt.measurement.kill_evidence import parse_events as parse_events
    from velopt.measurement.kill_evidence import read_counters as read_counters
    from velopt.measurement.label_budget import LabelBudget as LabelBudget
    from velopt.measurement.limit_knee import Knee as Knee
    from velopt.measurement.limit_knee import LimitCost as LimitCost
    from velopt.measurement.limit_knee import LimitSample as LimitSample
    from velopt.measurement.limit_knee import find_knee as find_knee
    from velopt.measurement.limit_probe import LimitReport as LimitReport
    from velopt.measurement.limit_probe import ProbeNotAllowed as ProbeNotAllowed
    from velopt.measurement.limit_probe import Reply as Reply
    from velopt.measurement.limit_probe import probe_limits as probe_limits
    from velopt.measurement.live_objects import LiveGauge as LiveGauge
    from velopt.measurement.live_reference_gate import ReferenceVerdict as ReferenceVerdict
    from velopt.measurement.live_reference_gate import (
        gate_against_reference as gate_against_reference,
    )
    from velopt.measurement.lock_release_probe import LockRelease as LockRelease
    from velopt.measurement.lock_release_probe import releases_lock as releases_lock
    from velopt.measurement.loop_lag import LagSummary as LagSummary
    from velopt.measurement.loop_lag import LoopLagProbe as LoopLagProbe
    from velopt.measurement.marked_requests import MarkedRequest as MarkedRequest
    from velopt.measurement.marked_requests import MarkedRun as MarkedRun
    from velopt.measurement.marked_requests import MarkReport as MarkReport
    from velopt.measurement.marked_requests import find_marks as find_marks
    from velopt.measurement.marked_requests import mark_changes_key as mark_changes_key
    from velopt.measurement.marked_requests import new_mark as new_mark
    from velopt.measurement.memory_kinds import MemoryKinds as MemoryKinds
    from velopt.measurement.memory_kinds import parse_memory_kinds as parse_memory_kinds
    from velopt.measurement.mergeable_histogram import Histogram as Histogram
    from velopt.measurement.mirrored_order import Comparison as Comparison
    from velopt.measurement.mirrored_order import compare as compare
    from velopt.measurement.mirrored_order import mirrored as mirrored
    from velopt.measurement.mutation_check import CheckFails as CheckFails
    from velopt.measurement.mutation_check import Mutant as Mutant
    from velopt.measurement.mutation_check import MutationReport as MutationReport
    from velopt.measurement.mutation_check import survivors as survivors
    from velopt.measurement.native_hang_dump import Gap as Gap
    from velopt.measurement.native_hang_dump import HangDump as HangDump
    from velopt.measurement.nested_sample import NestedSampler as NestedSampler
    from velopt.measurement.nested_sample import in_sample as in_sample
    from velopt.measurement.no_foreign_wait import ForeignWait as ForeignWait
    from velopt.measurement.no_foreign_wait import (
        find_waits_in_transactions as find_waits_in_transactions,
    )
    from velopt.measurement.noise_floor import NoiseFloor as NoiseFloor
    from velopt.measurement.noise_floor import NoiseVerdict as NoiseVerdict
    from velopt.measurement.noise_floor import against_noise as against_noise
    from velopt.measurement.observer_cost import ObserverCost as ObserverCost
    from velopt.measurement.observer_cost import measure_observer as measure_observer
    from velopt.measurement.oldest_waiting import OldestWaiting as OldestWaiting
    from velopt.measurement.open_loop import LoadResult as LoadResult
    from velopt.measurement.open_loop import run_closed_loop as run_closed_loop
    from velopt.measurement.open_loop import run_open_loop as run_open_loop
    from velopt.measurement.paired_interval import RatioInterval as RatioInterval
    from velopt.measurement.paired_interval import paired_bootstrap as paired_bootstrap
    from velopt.measurement.paired_interval import sign_flip_test as sign_flip_test
    from velopt.measurement.paired_interval import sign_test as sign_test
    from velopt.measurement.people_from_rate import PeopleEstimate as PeopleEstimate
    from velopt.measurement.people_from_rate import VoidEstimate as VoidEstimate
    from velopt.measurement.people_from_rate import people_per_unit as people_per_unit
    from velopt.measurement.positive_control import ControlledProbe as ControlledProbe
    from velopt.measurement.positive_control import ProbeResult as ProbeResult
    from velopt.measurement.probe_ladder import LadderReport as LadderReport
    from velopt.measurement.probe_ladder import LadderStep as LadderStep
    from velopt.measurement.probe_ladder import ParallelLevel as ParallelLevel
    from velopt.measurement.probe_ladder import ProbeRefused as ProbeRefused
    from velopt.measurement.probe_ladder import Rung as Rung
    from velopt.measurement.probe_ladder import climb_ladder as climb_ladder
    from velopt.measurement.probe_ladder import planned_calls as planned_calls
    from velopt.measurement.process_memory import MemorySnapshot as MemorySnapshot
    from velopt.measurement.process_memory import parse_linux as parse_linux
    from velopt.measurement.process_memory import total as total
    from velopt.measurement.purpose_ledger import OpenCall as OpenCall
    from velopt.measurement.purpose_ledger import PurposeLedger as PurposeLedger
    from velopt.measurement.purpose_ledger import PurposeTotals as PurposeTotals
    from velopt.measurement.ratchet_gate import Allowed as Allowed
    from velopt.measurement.ratchet_gate import NewInstance as NewInstance
    from velopt.measurement.ratchet_gate import RatchetReport as RatchetReport
    from velopt.measurement.ratchet_gate import Tally as Tally
    from velopt.measurement.ratchet_gate import check_ratchet as check_ratchet
    from velopt.measurement.ratchet_gate import line_counter as line_counter
    from velopt.measurement.ratchet_gate import update_ratchet as update_ratchet
    from velopt.measurement.rate_from_counters import CounterRate as CounterRate
    from velopt.measurement.rate_from_counters import RateReading as RateReading
    from velopt.measurement.reanchored_labels import Anchor as Anchor
    from velopt.measurement.reanchored_labels import Label as Label
    from velopt.measurement.reanchored_labels import LabelScore as LabelScore
    from velopt.measurement.reanchored_labels import ScoreComparison as ScoreComparison
    from velopt.measurement.reanchored_labels import compare_scores as compare_scores
    from velopt.measurement.reanchored_labels import content_digest as content_digest
    from velopt.measurement.reanchored_labels import reanchor as reanchor
    from velopt.measurement.reanchored_labels import score_answers as score_answers
    from velopt.measurement.reclaimable_memory import GroupMemory as GroupMemory
    from velopt.measurement.reclaimable_memory import read_group_memory as read_group_memory
    from velopt.measurement.reclaimable_memory import split_group_memory as split_group_memory
    from velopt.measurement.record_per_stream import StreamRecord as StreamRecord
    from velopt.measurement.record_per_stream import record_iterator as record_iterator
    from velopt.measurement.record_per_stream import record_stream as record_stream
    from velopt.measurement.reference_work import ReferencedRun as ReferencedRun
    from velopt.measurement.reference_work import ReferenceWork as ReferenceWork
    from velopt.measurement.reference_work import comparable as comparable
    from velopt.measurement.reference_work import fixed_work as fixed_work
    from velopt.measurement.repeat_share_sweep import Sweep as Sweep
    from velopt.measurement.repeat_share_sweep import SweepPoint as SweepPoint
    from velopt.measurement.repeat_share_sweep import repeat_trace as repeat_trace
    from velopt.measurement.repeat_share_sweep import sweep as sweep
    from velopt.measurement.replay_stages import StageRecorder as StageRecorder
    from velopt.measurement.request_switch import Switchable as Switchable
    from velopt.measurement.rerun_purity_check import RerunReport as RerunReport
    from velopt.measurement.rerun_purity_check import check_rerun as check_rerun
    from velopt.measurement.rerun_purity_check import run_order as run_order
    from velopt.measurement.retained_memory import MemoryAnatomy as MemoryAnatomy
    from velopt.measurement.retained_memory import RetainedVerdict as RetainedVerdict
    from velopt.measurement.retained_memory import explain_retained as explain_retained
    from velopt.measurement.retained_memory import memory_anatomy as memory_anatomy
    from velopt.measurement.ring_samples import FoldedSample as FoldedSample
    from velopt.measurement.ring_samples import RingSampler as RingSampler
    from velopt.measurement.rolled_back_write import CommitRefused as CommitRefused
    from velopt.measurement.rolled_back_write import RolledBackCost as RolledBackCost
    from velopt.measurement.rolled_back_write import StateChanged as StateChanged
    from velopt.measurement.rolled_back_write import measure_rolled_back as measure_rolled_back
    from velopt.measurement.rolled_back_write import sqlite_digest as sqlite_digest
    from velopt.measurement.run_gate import GateResult as GateResult
    from velopt.measurement.run_gate import MachineReading as MachineReading
    from velopt.measurement.run_gate import RunConditions as RunConditions
    from velopt.measurement.run_gate import parse_proc_stat as parse_proc_stat
    from velopt.measurement.run_gate import read_machine as read_machine
    from velopt.measurement.sampled_phases import CallReport as CallReport
    from velopt.measurement.sampled_phases import PhaseSampler as PhaseSampler
    from velopt.measurement.sampled_phases import PhaseShare as PhaseShare
    from velopt.measurement.self_disagreement import EquivalenceReport as EquivalenceReport
    from velopt.measurement.self_disagreement import Observable as Observable
    from velopt.measurement.self_disagreement import ObservableResult as ObservableResult
    from velopt.measurement.self_disagreement import Violation as Violation
    from velopt.measurement.self_disagreement import compare_versions as compare_versions
    from velopt.measurement.self_disagreement import same_order as same_order
    from velopt.measurement.self_disagreement import same_set as same_set
    from velopt.measurement.self_disagreement import same_value as same_value
    from velopt.measurement.self_disagreement import within as within
    from velopt.measurement.shadow_compare import ShadowCounts as ShadowCounts
    from velopt.measurement.shadow_compare import ShadowDifference as ShadowDifference
    from velopt.measurement.shadow_compare import ShadowRunner as ShadowRunner
    from velopt.measurement.share_within_target import TargetShare as TargetShare
    from velopt.measurement.share_within_target import share_within as share_within
    from velopt.measurement.slot_time_capacity import HeldSlots as HeldSlots
    from velopt.measurement.slot_time_capacity import SlotCapacity as SlotCapacity
    from velopt.measurement.slot_time_capacity import capacity_from_slots as capacity_from_slots
    from velopt.measurement.soak_runner import SoakPhase as SoakPhase
    from velopt.measurement.soak_runner import SoakSummary as SoakSummary
    from velopt.measurement.soak_runner import read_soak as read_soak
    from velopt.measurement.soak_runner import run_soak as run_soak
    from velopt.measurement.soak_verdict import GrowthVerdict as GrowthVerdict
    from velopt.measurement.soak_verdict import assess_growth as assess_growth
    from velopt.measurement.speed_covariate import SpeedAdjusted as SpeedAdjusted
    from velopt.measurement.speed_covariate import SpeedRun as SpeedRun
    from velopt.measurement.speed_covariate import adjust_for_speed as adjust_for_speed
    from velopt.measurement.speed_covariate import student_quantile as student_quantile
    from velopt.measurement.split_by_root import assign_split as assign_split
    from velopt.measurement.split_by_root import split_leaks as split_leaks
    from velopt.measurement.split_run_check import PartReport as PartReport
    from velopt.measurement.split_run_check import PartResources as PartResources
    from velopt.measurement.split_run_check import SplitCheck as SplitCheck
    from velopt.measurement.split_run_check import SplitPart as SplitPart
    from velopt.measurement.split_run_check import SplitPlan as SplitPlan
    from velopt.measurement.split_run_check import check_split as check_split
    from velopt.measurement.split_run_check import part_resources as part_resources
    from velopt.measurement.split_run_check import plan_split as plan_split
    from velopt.measurement.split_run_check import pytest_collected as pytest_collected
    from velopt.measurement.split_run_check import pytest_file as pytest_file
    from velopt.measurement.split_run_check import pytest_report as pytest_report
    from velopt.measurement.stack_sampler import FunctionShare as FunctionShare
    from velopt.measurement.stack_sampler import StackReport as StackReport
    from velopt.measurement.stack_sampler import StackSampler as StackSampler
    from velopt.measurement.stack_sampler import is_waiting as is_waiting
    from velopt.measurement.stage_times import StageClock as StageClock
    from velopt.measurement.stage_times import StageReport as StageReport
    from velopt.measurement.stage_times import StageTime as StageTime
    from velopt.measurement.stall_sampler import StallSampler as StallSampler
    from velopt.measurement.stall_sampler import StallSite as StallSite
    from velopt.measurement.stand_in_service import ServiceCounts as ServiceCounts
    from velopt.measurement.stand_in_service import ServiceReply as ServiceReply
    from velopt.measurement.stand_in_service import StandInService as StandInService
    from velopt.measurement.stratified_estimate import StratifiedRate as StratifiedRate
    from velopt.measurement.stratified_estimate import StratumRate as StratumRate
    from velopt.measurement.stratified_estimate import stratified_rate as stratified_rate
    from velopt.measurement.stream_timing import StreamTimer as StreamTimer
    from velopt.measurement.stream_timing import StreamTiming as StreamTiming
    from velopt.measurement.swapped_judgement import JudgeTally as JudgeTally
    from velopt.measurement.swapped_judgement import PairVerdict as PairVerdict
    from velopt.measurement.swapped_judgement import judge_pair as judge_pair
    from velopt.measurement.swapped_judgement import judge_pairs as judge_pairs
    from velopt.measurement.target_guard import DisposableTarget as DisposableTarget
    from velopt.measurement.target_guard import TargetRefused as TargetRefused
    from velopt.measurement.target_guard import require_disposable as require_disposable
    from velopt.measurement.tie_aware_equality import RankingMatch as RankingMatch
    from velopt.measurement.tie_aware_equality import same_ranking as same_ranking
    from velopt.measurement.tightened_limit_probe import MarginVerdict as MarginVerdict
    from velopt.measurement.tightened_limit_probe import margin_probe as margin_probe
    from velopt.measurement.trace_replay import KeySpace as KeySpace
    from velopt.measurement.trace_replay import ReplayReport as ReplayReport
    from velopt.measurement.trace_replay import TracedRequest as TracedRequest
    from velopt.measurement.trace_replay import generate_trace as generate_trace
    from velopt.measurement.trace_replay import key_space as key_space
    from velopt.measurement.trace_replay import replay_trace as replay_trace
    from velopt.measurement.treatment_readback import verified_arm as verified_arm
    from velopt.measurement.unchanged_control import AdjustedRatio as AdjustedRatio
    from velopt.measurement.unchanged_control import ControlledWindow as ControlledWindow
    from velopt.measurement.unchanged_control import adjusted_ratio as adjusted_ratio
    from velopt.measurement.underfill_counter import UnderfillCounter as UnderfillCounter
    from velopt.measurement.underfill_counter import UnderfillReport as UnderfillReport
    from velopt.measurement.wait_histogram import InstrumentedPool as InstrumentedPool
    from velopt.measurement.wait_histogram import PoolTimeout as PoolTimeout
    from velopt.measurement.wait_histogram import WaitSummary as WaitSummary
    from velopt.measurement.wait_histogram import WaitTimer as WaitTimer

__getattr__, __dir__, __all__ = exports(
    __name__,
    {
        "AdjustedRatio": "unchanged_control",
        "AgedReport": "aged_session_check",
        "AllocationReport": "allocation_profile",
        "AllocationSite": "allocation_profile",
        "ArmState": "arm_state_reset",
        "CUT": "first_loss_stage",
        "CacheCeiling": "cache_value_bound",
        "CallReport": "sampled_phases",
        "ChangedComparison": "changed_only",
        "ChaosFailure": "invariant_chaos",
        "ChaosReport": "invariant_chaos",
        "ChaosStep": "invariant_chaos",
        "CheckFails": "mutation_check",
        "CommitRefused": "rolled_back_write",
        "Comparison": "mirrored_order",
        "ControlledProbe": "positive_control",
        "ControlledWindow": "unchanged_control",
        "CounterFiles": "direct_counters",
        "CounterRate": "rate_from_counters",
        "CounterReading": "cost_per_success",
        "CounterSample": "direct_counters",
        "DROPPED": "first_loss_stage",
        "Difference": "differential_test",
        "DisposableTarget": "target_guard",
        "EventSpan": "durations_from_events",
        "FailingStep": "allocation_failure_sweep",
        "Fault": "fault_injection",
        "FaultEffect": "fault_injection",
        "FaultPlan": "fault_injection",
        "FoldedSample": "ring_samples",
        "ForeignWait": "no_foreign_wait",
        "FreshRun": "fresh_process_run",
        "FreshRunFailed": "fresh_process_run",
        "FreshRunTimeout": "fresh_process_run",
        "FunctionShare": "stack_sampler",
        "GateDecision": "fail_closed_gate",
        "GateResult": "run_gate",
        "GroupCounters": "kill_evidence",
        "GroupMemory": "reclaimable_memory",
        "GrowthVerdict": "soak_verdict",
        "HangEnded": "fault_injection",
        "HeldSlots": "slot_time_capacity",
        "Histogram": "mergeable_histogram",
        "IdleAttribution": "idle_attribution",
        "ImportCost": "import_cost",
        "InstrumentedPool": "wait_histogram",
        "Inventory": "cache_scope_inventory",
        "JobPeak": "job_peak",
        "JobPeakBusy": "job_peak",
        "JudgeTally": "swapped_judgement",
        "KeySpace": "trace_replay",
        "KillEvidence": "kill_evidence",
        "KillVerdict": "kill_evidence",
        "Knee": "limit_knee",
        "LabelBudget": "label_budget",
        "LagSummary": "loop_lag",
        "LifeEvent": "durations_from_events",
        "LimitCost": "limit_knee",
        "LimitReport": "limit_probe",
        "LimitSample": "limit_knee",
        "LiveGauge": "live_objects",
        "LoadResult": "open_loop",
        "LockRelease": "lock_release_probe",
        "LoopLagProbe": "loop_lag",
        "Loss": "first_loss_stage",
        "LossReport": "first_loss_stage",
        "MachineReading": "run_gate",
        "ManifestComparison": "comparable_runs",
        "MarginVerdict": "tightened_limit_probe",
        "MemoryAnatomy": "retained_memory",
        "MemoryKinds": "memory_kinds",
        "MemorySnapshot": "process_memory",
        "MemorySource": "job_peak",
        "MetricLimit": "fail_closed_gate",
        "Mutant": "mutation_check",
        "MutationReport": "mutation_check",
        "NEVER_ENTERED": "first_loss_stage",
        "NestedSampler": "nested_sample",
        "NoiseFloor": "noise_floor",
        "NoiseVerdict": "noise_floor",
        "NotComparable": "comparable_runs",
        "ObserverCost": "observer_cost",
        "OldestWaiting": "oldest_waiting",
        "OpenCall": "purpose_ledger",
        "Outcome": "differential_test",
        "PairVerdict": "swapped_judgement",
        "PeopleEstimate": "people_from_rate",
        "PeriodicProbe": "idle_attribution",
        "PhaseSampler": "sampled_phases",
        "PhaseShare": "sampled_phases",
        "PlanInvalid": "fault_injection",
        "PoolTimeout": "wait_histogram",
        "Presence": "capped_presence",
        "PresenceCounter": "capped_presence",
        "ProbeNotAllowed": "limit_probe",
        "ProbeResult": "positive_control",
        "ProcSource": "job_peak",
        "PurposeLedger": "purpose_ledger",
        "PurposeTotals": "purpose_ledger",
        "QueueSpan": "context_across_queue",
        "QueueTrace": "context_across_queue",
        "RankingMatch": "tie_aware_equality",
        "RateReading": "rate_from_counters",
        "RatioInterval": "paired_interval",
        "ReferenceVerdict": "live_reference_gate",
        "ReferenceWork": "reference_work",
        "ReferencedRun": "reference_work",
        "ReplayReport": "trace_replay",
        "Reply": "limit_probe",
        "RerunReport": "rerun_purity_check",
        "RetainedVerdict": "retained_memory",
        "RingSampler": "ring_samples",
        "RolledBackCost": "rolled_back_write",
        "RunConditions": "run_gate",
        "RunManifest": "comparable_runs",
        "SelectionCase": "first_loss_stage",
        "SelectionStage": "first_loss_stage",
        "ServiceCounts": "stand_in_service",
        "ServiceReply": "stand_in_service",
        "SettledCost": "deferred_work_window",
        "ShadowCounts": "shadow_compare",
        "ShadowDifference": "shadow_compare",
        "ShadowRunner": "shadow_compare",
        "SharedContainer": "cache_scope_inventory",
        "SlotCapacity": "slot_time_capacity",
        "SoakPhase": "soak_runner",
        "SoakSummary": "soak_runner",
        "SpanRecord": "free_when_off",
        "StackReport": "stack_sampler",
        "StackSampler": "stack_sampler",
        "StageClock": "stage_times",
        "StageRecorder": "replay_stages",
        "StageReport": "stage_times",
        "StageTime": "stage_times",
        "StallSampler": "stall_sampler",
        "StallSite": "stall_sampler",
        "StandInService": "stand_in_service",
        "StateChanged": "rolled_back_write",
        "StateDiffers": "arm_state_reset",
        "StepOutcome": "allocation_failure_sweep",
        "StillBusy": "idle_between_arms",
        "StratifiedRate": "stratified_estimate",
        "StratumRate": "stratified_estimate",
        "StreamRecord": "record_per_stream",
        "StreamTimer": "stream_timing",
        "StreamTiming": "stream_timing",
        "SuccessCost": "cost_per_success",
        "Sweep": "repeat_share_sweep",
        "SweepIncomplete": "allocation_failure_sweep",
        "SweepPoint": "repeat_share_sweep",
        "SweepReport": "allocation_failure_sweep",
        "Switchable": "request_switch",
        "TargetRefused": "target_guard",
        "TargetShare": "share_within_target",
        "Timing": "cpu_and_wall",
        "TraceContext": "context_across_queue",
        "TracedRequest": "trace_replay",
        "Tracer": "free_when_off",
        "UnderfillCounter": "underfill_counter",
        "UnderfillReport": "underfill_counter",
        "VoidEstimate": "people_from_rate",
        "WaitSummary": "wait_histogram",
        "WaitTimer": "wait_histogram",
        "WorkCounter": "effect_counters",
        "WorkMissing": "effect_counters",
        "adjusted_ratio": "unchanged_control",
        "against_noise": "noise_floor",
        "aged_vs_fresh": "aged_session_check",
        "allocation_report": "allocation_profile",
        "assess_growth": "soak_verdict",
        "assign_split": "split_by_root",
        "attribute_idle": "idle_attribution",
        "balanced_orders": "balanced_order",
        "break_even": "cache_value_bound",
        "cache_ceiling": "cache_value_bound",
        "capacity_from_slots": "slot_time_capacity",
        "cgroup_folder": "kill_evidence",
        "change_point": "aged_session_check",
        "check_rerun": "rerun_purity_check",
        "comparable": "reference_work",
        "compare": "mirrored_order",
        "compare_changed": "changed_only",
        "compare_functions": "differential_test",
        "compare_manifests": "comparable_runs",
        "cost_per_success": "cost_per_success",
        "counter_rates": "direct_counters",
        "cpu_clock_step": "cpu_and_wall",
        "decide": "fail_closed_gate",
        "digest_data": "comparable_runs",
        "explain_retained": "retained_memory",
        "find_knee": "limit_knee",
        "find_shared_containers": "cache_scope_inventory",
        "find_waits_in_transactions": "no_foreign_wait",
        "first_loss": "first_loss_stage",
        "fixed_work": "reference_work",
        "fresh_state": "arm_state_reset",
        "gate_against_reference": "live_reference_gate",
        "generate_trace": "trace_replay",
        "idle_rate": "cost_per_success",
        "import_cost": "import_cost",
        "in_sample": "nested_sample",
        "is_waiting": "stack_sampler",
        "judge_pair": "swapped_judgement",
        "judge_pairs": "swapped_judgement",
        "key_space": "trace_replay",
        "loops_for": "cpu_and_wall",
        "margin_probe": "tightened_limit_probe",
        "measure": "cpu_and_wall",
        "measure_observer": "observer_cost",
        "measure_rolled_back": "rolled_back_write",
        "memory_anatomy": "retained_memory",
        "memory_kinds": "memory_kinds",
        "mirrored": "mirrored_order",
        "noise_floor": "noise_floor",
        "pair_events": "durations_from_events",
        "paired_bootstrap": "paired_interval",
        "parse_events": "kill_evidence",
        "parse_linux": "process_memory",
        "parse_memory_kinds": "memory_kinds",
        "parse_proc_stat": "run_gate",
        "parse_resident": "job_peak",
        "parse_traceparent": "context_across_queue",
        "people_per_unit": "people_from_rate",
        "probe_limits": "limit_probe",
        "process_memory": "process_memory",
        "read_counters": "kill_evidence",
        "read_group_memory": "reclaimable_memory",
        "read_machine": "run_gate",
        "read_soak": "soak_runner",
        "read_sources": "cache_scope_inventory",
        "record_iterator": "record_per_stream",
        "record_stream": "record_per_stream",
        "releases_lock": "lock_release_probe",
        "repeat_trace": "repeat_share_sweep",
        "replay_steps": "invariant_chaos",
        "replay_trace": "trace_replay",
        "require_disposable": "target_guard",
        "require_work": "effect_counters",
        "run_chaos": "invariant_chaos",
        "run_closed_loop": "open_loop",
        "run_fresh": "fresh_process_run",
        "run_open_loop": "open_loop",
        "run_order": "rerun_purity_check",
        "run_soak": "soak_runner",
        "same_ranking": "tie_aware_equality",
        "settled_cost": "deferred_work_window",
        "share_within": "share_within_target",
        "sign_test": "paired_interval",
        "split_group_memory": "reclaimable_memory",
        "split_leaks": "split_by_root",
        "sqlite_digest": "rolled_back_write",
        "state_digest": "arm_state_reset",
        "stratified_rate": "stratified_estimate",
        "survivors": "mutation_check",
        "sweep": "repeat_share_sweep",
        "sweep_failures": "allocation_failure_sweep",
        "total": "process_memory",
        "verified_arm": "treatment_readback",
        "wait_until_idle": "idle_between_arms",
        "wait_until_idle_async": "idle_between_arms",
        "SpeedAdjusted": "speed_covariate",
        "SpeedRun": "speed_covariate",
        "adjust_for_speed": "speed_covariate",
        "student_quantile": "speed_covariate",
        "Gap": "native_hang_dump",
        "HangDump": "native_hang_dump",
        "EquivalenceReport": "self_disagreement",
        "Observable": "self_disagreement",
        "ObservableResult": "self_disagreement",
        "Violation": "self_disagreement",
        "compare_versions": "self_disagreement",
        "same_order": "self_disagreement",
        "same_set": "self_disagreement",
        "same_value": "self_disagreement",
        "within": "self_disagreement",
        "GroupResult": "at_risk_slice",
        "ReferenceCase": "at_risk_slice",
        "SliceDecision": "at_risk_slice",
        "SlicePlan": "at_risk_slice",
        "found_beyond": "at_risk_slice",
        "only_found_by": "at_risk_slice",
        "plan_gate": "at_risk_slice",
        "Allowed": "ratchet_gate",
        "NewInstance": "ratchet_gate",
        "RatchetReport": "ratchet_gate",
        "Tally": "ratchet_gate",
        "check_ratchet": "ratchet_gate",
        "line_counter": "ratchet_gate",
        "update_ratchet": "ratchet_gate",
        "AbandonedCause": "abandoned_resources",
        "LeaseWatch": "abandoned_resources",
        "BaselineFailed": "cancellation_sweep",
        "CancelSweepTooLong": "cancellation_sweep",
        "CancellationReport": "cancellation_sweep",
        "LandingFailure": "cancellation_sweep",
        "SweptRun": "cancellation_sweep",
        "Trial": "cancellation_sweep",
        "sweep_cancellations": "cancellation_sweep",
        "MarkReport": "marked_requests",
        "MarkedRequest": "marked_requests",
        "MarkedRun": "marked_requests",
        "find_marks": "marked_requests",
        "mark_changes_key": "marked_requests",
        "new_mark": "marked_requests",
        "LadderReport": "probe_ladder",
        "LadderStep": "probe_ladder",
        "ParallelLevel": "probe_ladder",
        "ProbeRefused": "probe_ladder",
        "Rung": "probe_ladder",
        "climb_ladder": "probe_ladder",
        "planned_calls": "probe_ladder",
        "PartReport": "split_run_check",
        "PartResources": "split_run_check",
        "SplitCheck": "split_run_check",
        "SplitPart": "split_run_check",
        "SplitPlan": "split_run_check",
        "check_split": "split_run_check",
        "part_resources": "split_run_check",
        "plan_split": "split_run_check",
        "pytest_collected": "split_run_check",
        "pytest_file": "split_run_check",
        "pytest_report": "split_run_check",
        "Anchor": "reanchored_labels",
        "Label": "reanchored_labels",
        "LabelScore": "reanchored_labels",
        "ScoreComparison": "reanchored_labels",
        "compare_scores": "reanchored_labels",
        "content_digest": "reanchored_labels",
        "reanchor": "reanchored_labels",
        "score_answers": "reanchored_labels",
        "AffectedSelection": "affected_tests",
        "ImportGraph": "affected_tests",
        "SelectionRule": "affected_tests",
        "affected_tests": "affected_tests",
        "build_import_graph": "affected_tests",
        "is_test_file": "affected_tests",
        "python_sources": "affected_tests",
        "GuardedRelay": "guarded_relay",
        "RelayReply": "guarded_relay",
        "RelayRequest": "guarded_relay",
        "Replay": "guarded_relay",
        "serve_relay": "guarded_relay",
        "Completion": "backlog_drain",
        "Drain": "backlog_drain",
        "DrainRate": "backlog_drain",
        "drain_backlog": "backlog_drain",
        "drain_rate": "backlog_drain",
        "sign_flip_test": "paired_interval",
    },
)
