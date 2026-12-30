"""A bulk import calls a helper; the helper stays bulk although it asks for more."""

from __future__ import annotations

from velopt.concurrency.inherited_priority import (
    WorkClass,
    current_class,
    pack_class,
    unpack_class,
    work_class,
)


def helper() -> str:
    with work_class(WorkClass.URGENT):
        return current_class().name


def main() -> None:
    print(f"outside any scope: {current_class().name}")
    with work_class(WorkClass.BULK):
        print(f"helper inside a bulk job runs as: {helper()}")
        queued = pack_class()
    print(f"stored with the queued job: {queued}")
    with work_class(unpack_class(queued)):
        print(f"the worker runs it as: {current_class().name}")
    print(f"damaged text gives: {unpack_class('wc1:???').name}")


if __name__ == "__main__":
    main()
