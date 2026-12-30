"""An owner for background tasks: keeps them, reports their failures and ends them with itself."""

from velopt.concurrency.owned_tasks.optimized import (
    OwnerClosed,
    TaskOwner,
    TasksStuck,
    TooManyTasks,
)

__all__ = ["OwnerClosed", "TaskOwner", "TasksStuck", "TooManyTasks"]
