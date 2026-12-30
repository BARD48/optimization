"""Accept slow work at once and send the signed result when it is ready."""

from velopt.reliability.accept_then_deliver.optimized import (
    AcceptDesk,
    Accepted,
    BadDelivery,
    CallView,
    KeyMismatch,
    allow_list,
    http_send,
    sign_delivery,
    verify_delivery,
)

__all__ = [
    "AcceptDesk",
    "Accepted",
    "BadDelivery",
    "CallView",
    "KeyMismatch",
    "allow_list",
    "http_send",
    "sign_delivery",
    "verify_delivery",
]
