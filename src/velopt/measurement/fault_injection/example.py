"""A client that retries survives planned faults. One plan proves nothing, and says so."""

from __future__ import annotations

from velopt.measurement.fault_injection import Fault, FaultPlan, PlanInvalid


class Store:
    def read(self, key: str) -> bytes:
        return f"value of {key};".encode()


def read_with_retry(store: Store, key: str, attempts: int = 3) -> bytes:
    for attempt in range(1, attempts + 1):
        try:
            value = store.read(key)
            if value.endswith(b";"):
                return value
        except ConnectionError:
            if attempt == attempts:
                raise
    raise ValueError(f"{key} is still incomplete after {attempts} attempts")


def main() -> None:
    store = Store()
    with FaultPlan(
        Fault("read", "error", calls=(1, 4)),
        Fault("read", "cut", calls=(2,)),
        Fault("read", "delay", calls=(6,), seconds=0.01),
    ) as plan:
        plan.patch(store, "read")
        values = [read_with_retry(store, key) for key in ("a", "b", "c")]
    print("the client got:", values)
    for effect in plan.effects:
        print(f"  call {effect.call}: {effect.fault.kind}, {effect.what}")
    try:
        with FaultPlan(Fault("read", "error", calls=(9,))) as plan:
            plan.patch(store, "read")
            read_with_retry(store, "a")
    except PlanInvalid as error:
        print("the second run is invalid:", error)


if __name__ == "__main__":
    main()
