"""A small service module: what is shared by everybody, and what has a reason."""

from __future__ import annotations

from velopt.measurement.cache_scope_inventory import baseline, find_shared_containers

SERVICE = """
from functools import lru_cache

SUFFIXES = {".txt": "text", ".pdf": "pdf"}
_cache = {}
_recent = []

class Templates:
    def __init__(self):
        self.loaded = {}

templates = Templates()

@lru_cache
def settings_for(tenant):
    return tenant

def remember(tenant, item):
    _cache[tenant] = item
    _recent.append(item)
"""


def main() -> None:
    sources = {"service": SERVICE}
    reasons = {"service:settings_for": "the tenant is the key", "service:gone": "old"}
    inventory = find_shared_containers(sources, reasons)
    print("found by name only:", ", ".join(baseline.grep_caches(sources)))
    print("constants that pass:", ", ".join(c.key for c in inventory.constants))
    for problem in inventory.problems:
        print(" ", problem)


if __name__ == "__main__":
    main()
