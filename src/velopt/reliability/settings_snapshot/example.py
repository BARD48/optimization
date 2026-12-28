"""Host and port change together. One reader sees half of the change, the other does not."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from velopt.reliability.settings_snapshot import LiveSettings
from velopt.reliability.settings_snapshot.baseline import StoreSettings


def main() -> None:
    store: dict[str, Any] = {"host": "old.example", "port": 1111}

    def validate(raw: Mapping[str, Any]) -> Mapping[str, Any]:
        if not 0 < raw["port"] < 65536:
            raise ValueError("port out of range")
        return raw

    direct = StoreSettings(lambda: dict(store))
    live = LiveSettings(lambda: dict(store), validate=validate, on_reject=lambda error: None)

    host, request = direct.get("host"), live.current
    store.update(host="new.example", port=2222)  # in the middle of a request
    live.refresh()
    print(f"reads from the store: {host}:{direct.get('port')}  (never existed)")
    print(f"keeps its snapshot:   {request.value['host']}:{request.value['port']}")
    print(f"next request:         version {live.current.version}, {dict(live.current.value)}")

    store["port"] = -1
    live.refresh()
    print(f"bad port in store:    still version {live.current.version}, {live.last_error!r}")


if __name__ == "__main__":
    main()
