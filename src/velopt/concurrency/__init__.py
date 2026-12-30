"""Limits, queues, locks and lanes for threads and event loops."""

from typing import TYPE_CHECKING

from velopt._lazy import exports

if TYPE_CHECKING:
    from velopt.concurrency.adaptive_limit import AdaptiveLimit as AdaptiveLimit
    from velopt.concurrency.adaptive_limit import LimitControl as LimitControl
    from velopt.concurrency.adaptive_limit import Slot as Slot
    from velopt.concurrency.awaited_pressure import BackgroundWork as BackgroundWork
    from velopt.concurrency.awaited_pressure import WaitLedger as WaitLedger
    from velopt.concurrency.awaited_pressure import background_work as background_work
    from velopt.concurrency.backlog_cap import BacklogCap as BacklogCap
    from velopt.concurrency.backlog_cap import Offer as Offer
    from velopt.concurrency.backlog_cap import Waiting as Waiting
    from velopt.concurrency.batch_collector import BatchCollector as BatchCollector
    from velopt.concurrency.best_first_budget import Explored as Explored
    from velopt.concurrency.best_first_budget import explore as explore
    from velopt.concurrency.bounded_executor import BoundedExecutor as BoundedExecutor
    from velopt.concurrency.bounded_executor import Busy as Busy
    from velopt.concurrency.bounded_pipeline import PipelineStats as PipelineStats
    from velopt.concurrency.bounded_pipeline import run_pipeline as run_pipeline
    from velopt.concurrency.bulk_windows import BulkSchedule as BulkSchedule
    from velopt.concurrency.bulk_windows import BulkWindow as BulkWindow
    from velopt.concurrency.bulkheads import Bulkheads as Bulkheads
    from velopt.concurrency.bulkheads import TooManyDependencies as TooManyDependencies
    from velopt.concurrency.bundled_followup import Checked as Checked
    from velopt.concurrency.bundled_followup import with_checks as with_checks
    from velopt.concurrency.byte_bounded_queue import ByteQueue as ByteQueue
    from velopt.concurrency.cancel_on_disconnect import ClientChannel as ClientChannel
    from velopt.concurrency.cancel_on_disconnect import ClientGone as ClientGone
    from velopt.concurrency.cancel_on_disconnect import run_while_connected as run_while_connected
    from velopt.concurrency.cancel_once import Stopped as Stopped
    from velopt.concurrency.cancel_once import stop_task as stop_task
    from velopt.concurrency.claim_gate import BacklogGate as BacklogGate
    from velopt.concurrency.coalesced_updates import Coalescer as Coalescer
    from velopt.concurrency.continuations_first import Admission as Admission
    from velopt.concurrency.continuations_first import AdmissionGate as AdmissionGate
    from velopt.concurrency.continuations_first import GateFull as GateFull
    from velopt.concurrency.cooperative_slices import sliced as sliced
    from velopt.concurrency.cost_estimate import CostModel as CostModel
    from velopt.concurrency.cost_estimate import Estimate as Estimate
    from velopt.concurrency.cost_weighted_limit import Charge as Charge
    from velopt.concurrency.cost_weighted_limit import WeightedAllowance as WeightedAllowance
    from velopt.concurrency.debounced_job import DebouncedJob as DebouncedJob
    from velopt.concurrency.dedicated_thread import OwnerThread as OwnerThread
    from velopt.concurrency.dependency_graph import SKIPPED as SKIPPED
    from velopt.concurrency.dependency_graph import GraphError as GraphError
    from velopt.concurrency.dependency_graph import Step as Step
    from velopt.concurrency.dependency_graph import run_graph as run_graph
    from velopt.concurrency.detached_scope import DetachedCounts as DetachedCounts
    from velopt.concurrency.detached_scope import DetachedOwner as DetachedOwner
    from velopt.concurrency.detached_scope import DetachedRefused as DetachedRefused
    from velopt.concurrency.detached_scope import DetachedTooLong as DetachedTooLong
    from velopt.concurrency.detached_scope import run_detached as run_detached
    from velopt.concurrency.direct_handoff import HandoffSemaphore as HandoffSemaphore
    from velopt.concurrency.distinct_yield import DistinctYield as DistinctYield
    from velopt.concurrency.distinct_yield import YieldVerdict as YieldVerdict
    from velopt.concurrency.drop_abandoned import AbandonableQueue as AbandonableQueue
    from velopt.concurrency.early_start import EarlyInputs as EarlyInputs
    from velopt.concurrency.early_start import start_early as start_early
    from velopt.concurrency.effect_reason import CancelReason as CancelReason
    from velopt.concurrency.effect_reason import JobCancelled as JobCancelled
    from velopt.concurrency.effect_reason import JobEnds as JobEnds
    from velopt.concurrency.effort_router import Effort as Effort
    from velopt.concurrency.effort_router import RouteCalibration as RouteCalibration
    from velopt.concurrency.effort_router import calibrate_routes as calibrate_routes
    from velopt.concurrency.effort_router import choose_effort as choose_effort
    from velopt.concurrency.escalate_in_place import Escalation as Escalation
    from velopt.concurrency.escalate_in_place import Escalator as Escalator
    from velopt.concurrency.escalate_in_place import StepReport as StepReport
    from velopt.concurrency.fair_turns import FairQueue as FairQueue
    from velopt.concurrency.fan_out_limit import gather_limited as gather_limited
    from velopt.concurrency.final_delegation import AnswerBroken as AnswerBroken
    from velopt.concurrency.final_delegation import Delegation as Delegation
    from velopt.concurrency.final_delegation import Entry as Entry
    from velopt.concurrency.final_delegation import NoAnswer as NoAnswer
    from velopt.concurrency.final_delegation import NothingFound as NothingFound
    from velopt.concurrency.final_delegation import coordinate as coordinate
    from velopt.concurrency.follower_recompute import guarded_shared as guarded_shared
    from velopt.concurrency.group_verdict import GroupVerdict as GroupVerdict
    from velopt.concurrency.group_verdict import MemberVerdict as MemberVerdict
    from velopt.concurrency.group_verdict import most_dissent as most_dissent
    from velopt.concurrency.host_spacing import PerKeySpacing as PerKeySpacing
    from velopt.concurrency.hot_swap_limit import SwappableLimit as SwappableLimit
    from velopt.concurrency.in_flight_per_key import PerKeyLimit as PerKeyLimit
    from velopt.concurrency.in_flight_per_key import TooManyInFlight as TooManyInFlight
    from velopt.concurrency.inherited_priority import DEFAULT_CLASS as DEFAULT_CLASS
    from velopt.concurrency.inherited_priority import WorkClass as WorkClass
    from velopt.concurrency.inherited_priority import carry as carry
    from velopt.concurrency.inherited_priority import current_class as current_class
    from velopt.concurrency.inherited_priority import pack_class as pack_class
    from velopt.concurrency.inherited_priority import unpack_class as unpack_class
    from velopt.concurrency.inherited_priority import work_class as work_class
    from velopt.concurrency.interim_notice import InterimNotices as InterimNotices
    from velopt.concurrency.interim_notice import Notice as Notice
    from velopt.concurrency.interim_notice import NoticeCounts as NoticeCounts
    from velopt.concurrency.judge_cascade import Cascade as Cascade
    from velopt.concurrency.judge_cascade import StageCounts as StageCounts
    from velopt.concurrency.judged_end_of_input import CompleteInput as CompleteInput
    from velopt.concurrency.judged_end_of_input import EndOfInput as EndOfInput
    from velopt.concurrency.judged_end_of_input import Question as Question
    from velopt.concurrency.keyed_lock import AsyncKeyedLock as AsyncKeyedLock
    from velopt.concurrency.keyed_lock import KeyedLock as KeyedLock
    from velopt.concurrency.latest_only import LatestOnly as LatestOnly
    from velopt.concurrency.layered_limits import LimitChain as LimitChain
    from velopt.concurrency.layered_limits import LimitDecision as LimitDecision
    from velopt.concurrency.layered_limits import LimitLayer as LimitLayer
    from velopt.concurrency.learned_judge import Borders as Borders
    from velopt.concurrency.learned_judge import Case as Case
    from velopt.concurrency.learned_judge import Judgement as Judgement
    from velopt.concurrency.learned_judge import LearnedCounts as LearnedCounts
    from velopt.concurrency.learned_judge import LearnedJudge as LearnedJudge
    from velopt.concurrency.learned_level_gate import GateCounts as GateCounts
    from velopt.concurrency.learned_level_gate import LevelGate as LevelGate
    from velopt.concurrency.learned_quota import LearnedQuota as LearnedQuota
    from velopt.concurrency.length_sorted_batches import PaddedBatch as PaddedBatch
    from velopt.concurrency.length_sorted_batches import batches_by_length as batches_by_length
    from velopt.concurrency.length_sorted_batches import map_by_length as map_by_length
    from velopt.concurrency.library_thread_caps import ThreadCaps as ThreadCaps
    from velopt.concurrency.library_thread_caps import child_environment as child_environment
    from velopt.concurrency.library_thread_caps import thread_caps as thread_caps
    from velopt.concurrency.library_thread_caps import usable_cores as usable_cores
    from velopt.concurrency.load_dependent_effort import EffortGovernor as EffortGovernor
    from velopt.concurrency.load_dependent_effort import GivenEffort as GivenEffort
    from velopt.concurrency.load_dependent_effort import Mark as Mark
    from velopt.concurrency.loops_apart import LoopHost as LoopHost
    from velopt.concurrency.loops_apart import LoopStatus as LoopStatus
    from velopt.concurrency.loops_apart import SqliteLease as SqliteLease
    from velopt.concurrency.narrow_lock import KeyedStore as KeyedStore
    from velopt.concurrency.no_progress_stop import NextStep as NextStep
    from velopt.concurrency.no_progress_stop import NoveltyGate as NoveltyGate
    from velopt.concurrency.no_progress_stop import RoundReport as RoundReport
    from velopt.concurrency.no_progress_stop import same_words as same_words
    from velopt.concurrency.off_loop import HeavyPool as HeavyPool
    from velopt.concurrency.off_loop import HeavyPoolBusy as HeavyPoolBusy
    from velopt.concurrency.off_loop import run_heavy as run_heavy
    from velopt.concurrency.overflow_route import OverflowRoute as OverflowRoute
    from velopt.concurrency.overflow_route import RouteCounts as RouteCounts
    from velopt.concurrency.own_echo import EchoCheck as EchoCheck
    from velopt.concurrency.own_echo import EchoEvidence as EchoEvidence
    from velopt.concurrency.own_echo import EchoVerdict as EchoVerdict
    from velopt.concurrency.owned_tasks import OwnerClosed as OwnerClosed
    from velopt.concurrency.owned_tasks import TaskOwner as TaskOwner
    from velopt.concurrency.owned_tasks import TasksStuck as TasksStuck
    from velopt.concurrency.owned_tasks import TooManyTasks as TooManyTasks
    from velopt.concurrency.pipelined_pieces import Correction as Correction
    from velopt.concurrency.pipelined_pieces import CorrectionTooLate as CorrectionTooLate
    from velopt.concurrency.pipelined_pieces import Piece as Piece
    from velopt.concurrency.pipelined_pieces import PieceStream as PieceStream
    from velopt.concurrency.pipelined_pieces import sentence_end as sentence_end
    from velopt.concurrency.plateau_stop import PlateauStop as PlateauStop
    from velopt.concurrency.plateau_stop import Repaired as Repaired
    from velopt.concurrency.predicted_input_start import PredictedStart as PredictedStart
    from velopt.concurrency.predicted_input_start import Prediction as Prediction
    from velopt.concurrency.predicted_input_start import SpeculationCounts as SpeculationCounts
    from velopt.concurrency.predicted_input_start import digest_of as digest_of
    from velopt.concurrency.prefetch_one import Prefetcher as Prefetcher
    from velopt.concurrency.prefetch_one import prefetch as prefetch
    from velopt.concurrency.pressure_signal import PressureReading as PressureReading
    from velopt.concurrency.pressure_signal import StallShares as StallShares
    from velopt.concurrency.pressure_signal import WaitPressure as WaitPressure
    from velopt.concurrency.pressure_signal import parse_pressure as parse_pressure
    from velopt.concurrency.pressure_signal import read_pressure as read_pressure
    from velopt.concurrency.promote_awaited import PromotingQueue as PromotingQueue
    from velopt.concurrency.race_cheap_path import race_verified as race_verified
    from velopt.concurrency.rate_window import MinuteQuota as MinuteQuota
    from velopt.concurrency.rate_window import QuotaRefused as QuotaRefused
    from velopt.concurrency.refusal_cause import RefusalCause as RefusalCause
    from velopt.concurrency.refusal_cause import RefusalJudge as RefusalJudge
    from velopt.concurrency.refusal_cause import WatchedCall as WatchedCall
    from velopt.concurrency.reserve_final_step import Allowance as Allowance
    from velopt.concurrency.reserve_final_step import BudgetSpent as BudgetSpent
    from velopt.concurrency.reserve_final_step import BudgetWithReserve as BudgetWithReserve
    from velopt.concurrency.reserve_final_step import Closed as Closed
    from velopt.concurrency.reserved_slots import PriorityLimiter as PriorityLimiter
    from velopt.concurrency.respond_then_refine import NewestShown as NewestShown
    from velopt.concurrency.respond_then_refine import Refined as Refined
    from velopt.concurrency.respond_then_refine import refining as refining
    from velopt.concurrency.self_disabling_extra import LiveView as LiveView
    from velopt.concurrency.self_disabling_extra import OptionalExtra as OptionalExtra
    from velopt.concurrency.shape_quota import ShapeQuota as ShapeQuota
    from velopt.concurrency.shape_quota import Verdict as Verdict
    from velopt.concurrency.shape_quota import shape_of as shape_of
    from velopt.concurrency.shared_deadline import Deadline as Deadline
    from velopt.concurrency.shared_deadline import DeadlineExceeded as DeadlineExceeded
    from velopt.concurrency.shared_poll import PollFailed as PollFailed
    from velopt.concurrency.shared_poll import SharedPoller as SharedPoller
    from velopt.concurrency.shared_poll import Watch as Watch
    from velopt.concurrency.shielded_acquire import acquire_safely as acquire_safely
    from velopt.concurrency.smallest_first import AgingQueue as AgingQueue
    from velopt.concurrency.stand_in_capture import BufferFull as BufferFull
    from velopt.concurrency.stand_in_capture import Dropped as Dropped
    from velopt.concurrency.stand_in_capture import Processed as Processed
    from velopt.concurrency.stand_in_capture import StandInCapture as StandInCapture
    from velopt.concurrency.stand_in_capture import StandInCounts as StandInCounts
    from velopt.concurrency.suspend_then_judge import SuspendCounts as SuspendCounts
    from velopt.concurrency.suspend_then_judge import SuspendThenJudge as SuspendThenJudge
    from velopt.concurrency.two_lanes import TooHeavy as TooHeavy
    from velopt.concurrency.two_lanes import TwoLanes as TwoLanes
    from velopt.concurrency.waiting_room import Place as Place
    from velopt.concurrency.waiting_room import RoomFull as RoomFull
    from velopt.concurrency.waiting_room import StartTooLate as StartTooLate
    from velopt.concurrency.waiting_room import WaitingRoom as WaitingRoom
    from velopt.concurrency.warm_child import JobFailed as JobFailed
    from velopt.concurrency.warm_child import Reply as Reply
    from velopt.concurrency.warm_child import WarmWorker as WarmWorker
    from velopt.concurrency.warm_child import WorkerCrashed as WorkerCrashed
    from velopt.concurrency.warm_child import WorkerError as WorkerError
    from velopt.concurrency.warm_child import WorkerTimeout as WorkerTimeout
    from velopt.concurrency.yield_to_foreground import ForegroundAware as ForegroundAware

__getattr__, __dir__, __all__ = exports(
    __name__,
    {
        "AbandonableQueue": "drop_abandoned",
        "AdaptiveLimit": "adaptive_limit",
        "Admission": "continuations_first",
        "AdmissionGate": "continuations_first",
        "AgingQueue": "smallest_first",
        "Allowance": "reserve_final_step",
        "AsyncKeyedLock": "keyed_lock",
        "BackgroundWork": "awaited_pressure",
        "BacklogGate": "claim_gate",
        "BatchCollector": "batch_collector",
        "BoundedExecutor": "bounded_executor",
        "BudgetSpent": "reserve_final_step",
        "BudgetWithReserve": "reserve_final_step",
        "BulkSchedule": "bulk_windows",
        "BulkWindow": "bulk_windows",
        "Bulkheads": "bulkheads",
        "Busy": "bounded_executor",
        "ByteQueue": "byte_bounded_queue",
        "CancelReason": "effect_reason",
        "Cascade": "judge_cascade",
        "ClientChannel": "cancel_on_disconnect",
        "ClientGone": "cancel_on_disconnect",
        "Closed": "reserve_final_step",
        "Coalescer": "coalesced_updates",
        "Correction": "pipelined_pieces",
        "CorrectionTooLate": "pipelined_pieces",
        "CostModel": "cost_estimate",
        "Deadline": "shared_deadline",
        "DeadlineExceeded": "shared_deadline",
        "DebouncedJob": "debounced_job",
        "DetachedCounts": "detached_scope",
        "DetachedOwner": "detached_scope",
        "DetachedRefused": "detached_scope",
        "DetachedTooLong": "detached_scope",
        "EarlyInputs": "early_start",
        "Effort": "effort_router",
        "Estimate": "cost_estimate",
        "Explored": "best_first_budget",
        "FairQueue": "fair_turns",
        "ForegroundAware": "yield_to_foreground",
        "GateFull": "continuations_first",
        "GraphError": "dependency_graph",
        "GroupVerdict": "group_verdict",
        "HandoffSemaphore": "direct_handoff",
        "HeavyPool": "off_loop",
        "HeavyPoolBusy": "off_loop",
        "JobCancelled": "effect_reason",
        "JobEnds": "effect_reason",
        "JobFailed": "warm_child",
        "KeyedLock": "keyed_lock",
        "KeyedStore": "narrow_lock",
        "LatestOnly": "latest_only",
        "LearnedQuota": "learned_quota",
        "LimitChain": "layered_limits",
        "LimitControl": "adaptive_limit",
        "LimitDecision": "layered_limits",
        "LimitLayer": "layered_limits",
        "LiveView": "self_disabling_extra",
        "MemberVerdict": "group_verdict",
        "MinuteQuota": "rate_window",
        "NewestShown": "respond_then_refine",
        "NextStep": "no_progress_stop",
        "NoveltyGate": "no_progress_stop",
        "OptionalExtra": "self_disabling_extra",
        "OverflowRoute": "overflow_route",
        "OwnerClosed": "owned_tasks",
        "OwnerThread": "dedicated_thread",
        "PaddedBatch": "length_sorted_batches",
        "PerKeyLimit": "in_flight_per_key",
        "PerKeySpacing": "host_spacing",
        "Piece": "pipelined_pieces",
        "PieceStream": "pipelined_pieces",
        "PipelineStats": "bounded_pipeline",
        "Place": "waiting_room",
        "PollFailed": "shared_poll",
        "Prefetcher": "prefetch_one",
        "PressureReading": "pressure_signal",
        "PriorityLimiter": "reserved_slots",
        "PromotingQueue": "promote_awaited",
        "QuotaRefused": "rate_window",
        "Refined": "respond_then_refine",
        "RefusalCause": "refusal_cause",
        "RefusalJudge": "refusal_cause",
        "Reply": "warm_child",
        "RoomFull": "waiting_room",
        "RoundReport": "no_progress_stop",
        "RouteCalibration": "effort_router",
        "RouteCounts": "overflow_route",
        "SKIPPED": "dependency_graph",
        "SharedPoller": "shared_poll",
        "Slot": "adaptive_limit",
        "StageCounts": "judge_cascade",
        "StallShares": "pressure_signal",
        "StartTooLate": "waiting_room",
        "Step": "dependency_graph",
        "Stopped": "cancel_once",
        "SwappableLimit": "hot_swap_limit",
        "TaskOwner": "owned_tasks",
        "TasksStuck": "owned_tasks",
        "ThreadCaps": "library_thread_caps",
        "TooHeavy": "two_lanes",
        "TooManyDependencies": "bulkheads",
        "TooManyInFlight": "in_flight_per_key",
        "TooManyTasks": "owned_tasks",
        "TwoLanes": "two_lanes",
        "WaitLedger": "awaited_pressure",
        "WaitPressure": "pressure_signal",
        "WaitingRoom": "waiting_room",
        "WarmWorker": "warm_child",
        "Watch": "shared_poll",
        "WatchedCall": "refusal_cause",
        "WorkerCrashed": "warm_child",
        "WorkerError": "warm_child",
        "WorkerTimeout": "warm_child",
        "acquire_safely": "shielded_acquire",
        "background_work": "awaited_pressure",
        "batches_by_length": "length_sorted_batches",
        "calibrate_routes": "effort_router",
        "child_environment": "library_thread_caps",
        "choose_effort": "effort_router",
        "explore": "best_first_budget",
        "gather_limited": "fan_out_limit",
        "guarded_shared": "follower_recompute",
        "map_by_length": "length_sorted_batches",
        "most_dissent": "group_verdict",
        "parse_pressure": "pressure_signal",
        "prefetch": "prefetch_one",
        "race_verified": "race_cheap_path",
        "read_pressure": "pressure_signal",
        "refining": "respond_then_refine",
        "run_detached": "detached_scope",
        "run_graph": "dependency_graph",
        "run_heavy": "off_loop",
        "run_pipeline": "bounded_pipeline",
        "run_while_connected": "cancel_on_disconnect",
        "same_words": "no_progress_stop",
        "sentence_end": "pipelined_pieces",
        "sliced": "cooperative_slices",
        "start_early": "early_start",
        "stop_task": "cancel_once",
        "thread_caps": "library_thread_caps",
        "usable_cores": "library_thread_caps",
        "EffortGovernor": "load_dependent_effort",
        "GivenEffort": "load_dependent_effort",
        "Mark": "load_dependent_effort",
        "DEFAULT_CLASS": "inherited_priority",
        "WorkClass": "inherited_priority",
        "carry": "inherited_priority",
        "current_class": "inherited_priority",
        "pack_class": "inherited_priority",
        "unpack_class": "inherited_priority",
        "work_class": "inherited_priority",
        "PredictedStart": "predicted_input_start",
        "Prediction": "predicted_input_start",
        "SpeculationCounts": "predicted_input_start",
        "digest_of": "predicted_input_start",
        "ShapeQuota": "shape_quota",
        "Verdict": "shape_quota",
        "shape_of": "shape_quota",
        "Checked": "bundled_followup",
        "with_checks": "bundled_followup",
        "Charge": "cost_weighted_limit",
        "WeightedAllowance": "cost_weighted_limit",
        "LoopHost": "loops_apart",
        "LoopStatus": "loops_apart",
        "SqliteLease": "loops_apart",
        "Escalation": "escalate_in_place",
        "Escalator": "escalate_in_place",
        "StepReport": "escalate_in_place",
        "PlateauStop": "plateau_stop",
        "Repaired": "plateau_stop",
        "BacklogCap": "backlog_cap",
        "Offer": "backlog_cap",
        "Waiting": "backlog_cap",
        "CompleteInput": "judged_end_of_input",
        "EndOfInput": "judged_end_of_input",
        "Question": "judged_end_of_input",
        "SuspendCounts": "suspend_then_judge",
        "SuspendThenJudge": "suspend_then_judge",
        "BufferFull": "stand_in_capture",
        "Dropped": "stand_in_capture",
        "Processed": "stand_in_capture",
        "StandInCapture": "stand_in_capture",
        "StandInCounts": "stand_in_capture",
        "InterimNotices": "interim_notice",
        "Notice": "interim_notice",
        "NoticeCounts": "interim_notice",
        "AnswerBroken": "final_delegation",
        "Delegation": "final_delegation",
        "Entry": "final_delegation",
        "NoAnswer": "final_delegation",
        "NothingFound": "final_delegation",
        "coordinate": "final_delegation",
        "Borders": "learned_judge",
        "Case": "learned_judge",
        "Judgement": "learned_judge",
        "LearnedCounts": "learned_judge",
        "LearnedJudge": "learned_judge",
        "DistinctYield": "distinct_yield",
        "YieldVerdict": "distinct_yield",
        "EchoCheck": "own_echo",
        "EchoEvidence": "own_echo",
        "EchoVerdict": "own_echo",
        "GateCounts": "learned_level_gate",
        "LevelGate": "learned_level_gate",
    },
)
