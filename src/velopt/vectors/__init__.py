"""Lists of floats: checking, scaling, writing and moving them."""

from typing import TYPE_CHECKING

from velopt._lazy import exports

if TYPE_CHECKING:
    from velopt.vectors.batch_parse import parse_vector_batch as parse_vector_batch
    from velopt.vectors.convert_kept_only import parse_prefix as parse_prefix
    from velopt.vectors.fused_pipeline import VectorError as VectorError
    from velopt.vectors.fused_pipeline import vectors_to_text as vectors_to_text
    from velopt.vectors.index_order import order_by_index as order_by_index
    from velopt.vectors.normalize_batch import normalize as normalize
    from velopt.vectors.normalize_batch import normalize_batch as normalize_batch
    from velopt.vectors.packed_transport import pack_vectors as pack_vectors
    from velopt.vectors.packed_transport import unpack_vectors as unpack_vectors
    from velopt.vectors.pass_stored_text import copy_vector_text as copy_vector_text
    from velopt.vectors.truncate import truncate as truncate
    from velopt.vectors.vector_text import vector_text as vector_text

__getattr__, __dir__, __all__ = exports(
    __name__,
    {
        "parse_vector_batch": "batch_parse",
        "parse_prefix": "convert_kept_only",
        "VectorError": "fused_pipeline",
        "vectors_to_text": "fused_pipeline",
        "order_by_index": "index_order",
        "normalize": "normalize_batch",
        "normalize_batch": "normalize_batch",
        "pack_vectors": "packed_transport",
        "unpack_vectors": "packed_transport",
        "copy_vector_text": "pass_stored_text",
        "truncate": "truncate",
        "vector_text": "vector_text",
    },
)
