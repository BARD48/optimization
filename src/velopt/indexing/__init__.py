"""Finding, ranking and comparing in memory without looking at everything."""

from typing import TYPE_CHECKING

from velopt._lazy import exports

if TYPE_CHECKING:
    from velopt.indexing.affected_only import DependencyMap as DependencyMap
    from velopt.indexing.affected_only import Selection as Selection
    from velopt.indexing.affected_only import affected_jobs as affected_jobs
    from velopt.indexing.block_max_topk import BlockMaxIndex as BlockMaxIndex
    from velopt.indexing.block_max_topk import TopHits as TopHits
    from velopt.indexing.bound_cascade import BestMatch as BestMatch
    from velopt.indexing.bound_cascade import SimilarPairs as SimilarPairs
    from velopt.indexing.bound_cascade import best_match as best_match
    from velopt.indexing.bound_cascade import similar_pairs as similar_pairs
    from velopt.indexing.boundary_ties import StableTop as StableTop
    from velopt.indexing.boundary_ties import top_k_with_ties as top_k_with_ties
    from velopt.indexing.bounded_mismatch import within_mismatches as within_mismatches
    from velopt.indexing.calibrated_gate import Calibration as Calibration
    from velopt.indexing.calibrated_gate import Gate as Gate
    from velopt.indexing.calibrated_gate import choose_threshold as choose_threshold
    from velopt.indexing.cap_probe import CappedMatches as CappedMatches
    from velopt.indexing.cap_probe import matches_or_overflow as matches_or_overflow
    from velopt.indexing.collapse_duplicates import DistinctText as DistinctText
    from velopt.indexing.collapse_duplicates import distinct_first_k as distinct_first_k
    from velopt.indexing.corpus_spelling import Restored as Restored
    from velopt.indexing.corpus_spelling import SpellingMap as SpellingMap
    from velopt.indexing.corpus_spelling import fold_letters as fold_letters
    from velopt.indexing.corpus_spelling import restore_from_sample as restore_from_sample
    from velopt.indexing.decode_once import score_decoded as score_decoded
    from velopt.indexing.deletion_index import FuzzyVocabulary as FuzzyVocabulary
    from velopt.indexing.distinct_first import transform_counts as transform_counts
    from velopt.indexing.empty_match_pattern import find_empty_matches as find_empty_matches
    from velopt.indexing.empty_match_pattern import safe_remove_pattern as safe_remove_pattern
    from velopt.indexing.exclusion_filter import MemberFilter as MemberFilter
    from velopt.indexing.exclusion_filter import choose_filter as choose_filter
    from velopt.indexing.extra_candidates import FusedHits as FusedHits
    from velopt.indexing.extra_candidates import fused_search as fused_search
    from velopt.indexing.extra_candidates import lost_words as lost_words
    from velopt.indexing.forward_replace import Repair as Repair
    from velopt.indexing.forward_replace import replace_forward as replace_forward
    from velopt.indexing.guaranteed_share_per_source import Pooled as Pooled
    from velopt.indexing.guaranteed_share_per_source import merge_with_floor as merge_with_floor
    from velopt.indexing.guaranteed_share_per_source import reachable_sources as reachable_sources
    from velopt.indexing.hash_index import RecordIndex as RecordIndex
    from velopt.indexing.hash_index import UnhashableKey as UnhashableKey
    from velopt.indexing.incremental_pairing import PairChange as PairChange
    from velopt.indexing.incremental_pairing import PairKeeper as PairKeeper
    from velopt.indexing.local_retokenize import TokenChange as TokenChange
    from velopt.indexing.local_retokenize import TokenizedText as TokenizedText
    from velopt.indexing.merge_then_final import CombinedHits as CombinedHits
    from velopt.indexing.merge_then_final import search_parts as search_parts
    from velopt.indexing.new_items_only import Rescorer as Rescorer
    from velopt.indexing.normalized_change_key import ChangeKey as ChangeKey
    from velopt.indexing.normalized_change_key import ContentKey as ContentKey
    from velopt.indexing.normalized_change_key import KeyVerdict as KeyVerdict
    from velopt.indexing.partitioned_search import PartitionedHits as PartitionedHits
    from velopt.indexing.partitioned_search import PartitionedIndex as PartitionedIndex
    from velopt.indexing.positional_windows import SimilarWindow as SimilarWindow
    from velopt.indexing.positional_windows import find_similar_windows as find_similar_windows
    from velopt.indexing.predicate_order import PredicateChain as PredicateChain
    from velopt.indexing.predicate_order import cheapest_first as cheapest_first
    from velopt.indexing.prepared_query import ItemFeatures as ItemFeatures
    from velopt.indexing.prepared_query import MatchScore as MatchScore
    from velopt.indexing.prepared_query import Prepared as Prepared
    from velopt.indexing.prepared_query import prepare_item as prepare_item
    from velopt.indexing.prepared_query import score_all as score_all
    from velopt.indexing.reduced_precision_scan import NarrowIndex as NarrowIndex
    from velopt.indexing.reduced_precision_scan import exact_dot as exact_dot
    from velopt.indexing.repeated_block_filter import FilteredPages as FilteredPages
    from velopt.indexing.repeated_block_filter import page_furniture as page_furniture
    from velopt.indexing.selectivity_choice import AdaptiveLookup as AdaptiveLookup
    from velopt.indexing.selectivity_choice import NewestFound as NewestFound
    from velopt.indexing.skip_unchanged import Manifest as Manifest
    from velopt.indexing.skip_unchanged import RunReport as RunReport
    from velopt.indexing.sparse_model import SparseLinear as SparseLinear
    from velopt.indexing.sparse_model import SparseModelError as SparseModelError
    from velopt.indexing.stable_scores import rank_key as rank_key
    from velopt.indexing.stable_scores import stable_sum as stable_sum
    from velopt.indexing.threshold_prune import BoundError as BoundError
    from velopt.indexing.threshold_prune import Scored as Scored
    from velopt.indexing.threshold_prune import ScorePart as ScorePart
    from velopt.indexing.threshold_prune import score_above as score_above
    from velopt.indexing.top_k_heap import top_k as top_k
    from velopt.indexing.variant_set import VariantMatcher as VariantMatcher
    from velopt.indexing.widening_fetch import Matching as Matching
    from velopt.indexing.widening_fetch import first_k_matching as first_k_matching

__getattr__, __dir__, __all__ = exports(
    __name__,
    {
        "DependencyMap": "affected_only",
        "Selection": "affected_only",
        "affected_jobs": "affected_only",
        "BlockMaxIndex": "block_max_topk",
        "TopHits": "block_max_topk",
        "BestMatch": "bound_cascade",
        "SimilarPairs": "bound_cascade",
        "best_match": "bound_cascade",
        "similar_pairs": "bound_cascade",
        "StableTop": "boundary_ties",
        "top_k_with_ties": "boundary_ties",
        "within_mismatches": "bounded_mismatch",
        "Calibration": "calibrated_gate",
        "Gate": "calibrated_gate",
        "choose_threshold": "calibrated_gate",
        "CappedMatches": "cap_probe",
        "matches_or_overflow": "cap_probe",
        "DistinctText": "collapse_duplicates",
        "distinct_first_k": "collapse_duplicates",
        "score_decoded": "decode_once",
        "FuzzyVocabulary": "deletion_index",
        "transform_counts": "distinct_first",
        "find_empty_matches": "empty_match_pattern",
        "safe_remove_pattern": "empty_match_pattern",
        "MemberFilter": "exclusion_filter",
        "choose_filter": "exclusion_filter",
        "FusedHits": "extra_candidates",
        "fused_search": "extra_candidates",
        "lost_words": "extra_candidates",
        "Repair": "forward_replace",
        "replace_forward": "forward_replace",
        "RecordIndex": "hash_index",
        "UnhashableKey": "hash_index",
        "PairChange": "incremental_pairing",
        "PairKeeper": "incremental_pairing",
        "TokenChange": "local_retokenize",
        "TokenizedText": "local_retokenize",
        "CombinedHits": "merge_then_final",
        "search_parts": "merge_then_final",
        "Rescorer": "new_items_only",
        "PartitionedHits": "partitioned_search",
        "PartitionedIndex": "partitioned_search",
        "SimilarWindow": "positional_windows",
        "find_similar_windows": "positional_windows",
        "PredicateChain": "predicate_order",
        "cheapest_first": "predicate_order",
        "ItemFeatures": "prepared_query",
        "MatchScore": "prepared_query",
        "Prepared": "prepared_query",
        "prepare_item": "prepared_query",
        "score_all": "prepared_query",
        "NarrowIndex": "reduced_precision_scan",
        "exact_dot": "reduced_precision_scan",
        "FilteredPages": "repeated_block_filter",
        "page_furniture": "repeated_block_filter",
        "AdaptiveLookup": "selectivity_choice",
        "NewestFound": "selectivity_choice",
        "Manifest": "skip_unchanged",
        "RunReport": "skip_unchanged",
        "SparseLinear": "sparse_model",
        "SparseModelError": "sparse_model",
        "rank_key": "stable_scores",
        "stable_sum": "stable_scores",
        "BoundError": "threshold_prune",
        "ScorePart": "threshold_prune",
        "Scored": "threshold_prune",
        "score_above": "threshold_prune",
        "top_k": "top_k_heap",
        "VariantMatcher": "variant_set",
        "Matching": "widening_fetch",
        "first_k_matching": "widening_fetch",
        "ChangeKey": "normalized_change_key",
        "ContentKey": "normalized_change_key",
        "KeyVerdict": "normalized_change_key",
        "Pooled": "guaranteed_share_per_source",
        "merge_with_floor": "guaranteed_share_per_source",
        "reachable_sources": "guaranteed_share_per_source",
        "Restored": "corpus_spelling",
        "SpellingMap": "corpus_spelling",
        "fold_letters": "corpus_spelling",
        "restore_from_sample": "corpus_spelling",
    },
)
