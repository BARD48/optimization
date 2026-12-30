"""One key keeps going to one replica, and a new replica takes only a few keys."""

from __future__ import annotations

from velopt.caching.key_affinity_routing import AffinityRouter


def main() -> None:
    router = AffinityRouter(["a", "b", "c"])
    keys = [f"user-{n}" for n in range(1000)]
    before = {key: router.ranking(key)[0] for key in keys}
    with router.route("user-7") as first, router.route("user-7") as second:
        print(f"two requests at once for user-7: {first.replica} and {second.replica}")
    router.set_replicas(["a", "b", "c", "d"])
    moved = sum(before[key] != router.ranking(key)[0] for key in keys)
    print(f"keys moved when a fourth replica came: {moved} of {len(keys)}")


if __name__ == "__main__":
    main()
