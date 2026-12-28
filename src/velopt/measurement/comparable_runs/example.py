"""Four runs that all belong to "the search benchmark". Which ones may be compared?"""

from __future__ import annotations

from dataclasses import replace

from velopt.measurement.comparable_runs import RunManifest, compare_manifests, digest_data
from velopt.measurement.comparable_runs.baseline import same_series


def main() -> None:
    rows = [f"row {number}".encode() for number in range(1000)]
    monday = RunManifest(
        data=digest_data(rows),
        settings={"workers": 4, "cache": True},
        versions={"library": "2.1"},
    )
    runs = {
        "the same again": monday,
        "a new library": replace(monday, versions={**monday.versions, "library": "2.2"}),
        "fewer rows": replace(monday, data=digest_data(rows[:900])),
        "more workers, new library": replace(
            monday,
            settings={"workers": 8, "cache": True},
            versions={**monday.versions, "library": "2.2"},
        ),
    }
    print(f"by their file names: {same_series('search-2024-05-06.json', 'search-2024-05-07.json')}")
    print("by their manifests, for a test of the library:")
    allow = ["versions.library"]
    for name, run in runs.items():
        result = compare_manifests(monday, run, allow=allow)
        reason = "; ".join(result.reasons) or "; ".join(result.allowed) or "no difference"
        print(f"  {name:<26} {'yes' if result.comparable else 'no':<4} {reason}")
    try:
        RunManifest(data=monday.data, settings={"input": "/home/somebody/rows.csv"})
    except ValueError as error:
        print(f"refused: {error}")


if __name__ == "__main__":
    main()
