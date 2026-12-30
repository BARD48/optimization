"""List exporters, load the one that is needed, and find a reference that is broken."""

from __future__ import annotations

import sys

from velopt.memory.light_registry import Registry, UnknownPlugin


def main() -> None:
    exporters = Registry()
    exporters.add("plist", "plistlib:dumps", "Apple property list")
    exporters.add("json", "json:dumps", "JSON text")
    exporters.add("yaml", "json:dump_yaml", "a reference with a mistake in it")

    before = "plistlib" in sys.modules
    for plugin in exporters:
        print(f"{plugin.name:6} {plugin.description}")
    print("listing loaded a plugin:", ("plistlib" in sys.modules) != before)
    print("json:", exporters.load("json")({"a": 1}))
    try:
        exporters.load("xml")
    except UnknownPlugin as error:
        print("unknown:", error)
    print("verify:", *exporters.verify(), sep="\n  ")


if __name__ == "__main__":
    main()
