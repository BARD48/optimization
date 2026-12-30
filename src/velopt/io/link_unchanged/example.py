"""Make a variant of a folder, change its settings, and look at what was written."""

from __future__ import annotations

from velopt.io.link_unchanged import clone_tree, replace_file
from velopt.io.link_unchanged.baseline import copy_tree
from velopt.io.link_unchanged.benchmark import SETTINGS, Workspace


def main() -> None:
    workspace = Workspace(files=3, size=1 << 20)
    source = workspace.source
    copied = copy_tree(source, workspace.root / "copied")
    variant = workspace.root / "variant"
    report = clone_tree(source, variant, edited=["settings"])
    print("a folder with three files of 1 MiB and one with settings")
    print(f"copy everything: {copied.copied_bytes:>9,} bytes written")
    print(f"link what stays: {report.copied_bytes:>9,} bytes written, {report.linked} files shared")

    (variant / SETTINGS).write_bytes(b'{"variant": 1}')  # a real copy, so this is safe
    part = "data/part-0.bin"
    replace_file(variant / part, b"other data")  # shared, so it is replaced and not changed
    print("\nin the variant, the settings and one shared file are now different")
    print(f"settings of the source:    {(source / SETTINGS).read_bytes().decode()}")
    print(f"shared file of the source: still {(source / part).stat().st_size:,} bytes")
    workspace.remove()


if __name__ == "__main__":
    main()
