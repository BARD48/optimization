"""Build a small site twice; one image changes in between."""

from __future__ import annotations

import tempfile
from pathlib import Path

from velopt.io.immutable_assets import cache_headers, fingerprint_tree

SITE = {
    "index.html": b'<link rel="stylesheet" href="css/site.css"><script src="app.js"></script>',
    "css/site.css": b"body { background: url(../img/sky.png) }",
    "img/sky.png": b"first picture",
    "app.js": b"console.log('hello')",
}


def main() -> None:
    with tempfile.TemporaryDirectory() as folder:
        source, target = Path(folder, "source"), Path(folder, "site")
        for name, content in SITE.items():
            path = source / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(content)
        first = fingerprint_tree(source, target)
        for name, published in first.names.items():
            print(f"{name:13} {published:32} {cache_headers(published)['Cache-Control']}")
        print((target / "index.html").read_text())

        (source / "img/sky.png").write_bytes(b"another picture")
        second = fingerprint_tree(source, target)
        changed = [name for name in SITE if first.names[name] != second.names[name]]
        print("new names after the change:", ", ".join(changed))
        print("the old ones are still there:", (target / first.names["css/site.css"]).exists())


if __name__ == "__main__":
    main()
