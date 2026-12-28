"""Three partitions during a rollout: one migrated, one waiting, one out of reach."""

from __future__ import annotations

from velopt.reliability.compatible_rollout import SchemaGate, SchemaTooOld, SchemaUnknown


def main() -> None:
    versions = {"north": 7, "south": 6}
    now = 0.0
    reads: list[str] = []

    def read_version(partition: str) -> int:
        reads.append(partition)
        if partition not in versions:
            raise TimeoutError("no answer")
        return versions[partition]

    gate = SchemaGate(read_version, needs=7, recheck=5, clock=lambda: now)

    def request(partition: str) -> None:
        try:
            gate.check(partition)
            print(f"  {partition}: served")
        except SchemaTooOld as error:
            print(f"  {partition}: 503, try again soon ({error})")
        except SchemaUnknown as error:
            print(f"  {partition}: 503, store not reachable ({error})")

    for title in ("first requests", "a second later", "after the migration of south"):
        print(title)
        for partition in ("north", "south", "west"):
            request(partition)
        now += 1
        if title == "a second later":
            versions["south"], now = 7, now + 5
    print(f"version reads: {reads}")


if __name__ == "__main__":
    main()
