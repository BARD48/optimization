"""Claim only a job whose resource has room, instead of claiming, looking and giving back."""

from velopt.database.eligible_claim.optimized import (
    ResourceJob,
    claim_if_free,
    create_resource_queue,
    end_resource_job,
)

__all__ = ["ResourceJob", "claim_if_free", "create_resource_queue", "end_resource_job"]
