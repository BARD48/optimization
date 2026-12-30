"""Pack a small project, work on the copy, and see what was left out."""

from __future__ import annotations

import tempfile
from pathlib import Path

from velopt.io.staged_tree import pack_tree, unpack_tree


def main() -> None:
    with tempfile.TemporaryDirectory() as there:
        project = Path(there)
        (project / "app.py").write_text("print('hello')\n")
        (project / "node_modules").mkdir()
        (project / "node_modules" / "big.js").write_bytes(bytes(100_000))
        with unpack_tree(pack_tree(project, revision="r42")) as tree:
            print("revision:", tree.revision, "files:", tree.files, "bytes:", tree.bytes)
            print("seen:", sorted(path.name for path in tree.root.iterdir()))
            for rule, out in tree.left_out.items():
                print(f"left out by {rule}: {out.files} file(s), {out.bytes} bytes")
        print("copy removed:", not tree.root.exists())


if __name__ == "__main__":
    main()
