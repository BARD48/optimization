"""A caller who may see nearly every folder, and what becomes of a new one."""

from __future__ import annotations

from velopt.indexing.exclusion_filter import choose_filter


def main() -> None:
    folders = [f"folder-{number}" for number in range(1_000)]
    allowed = [folder for folder in folders if folder != "folder-13"]
    print("new members  kind     length  folder-7  folder-13  folder-new  no folder")
    for new_members in ("either", "allow", "deny"):
        keep = choose_filter(allowed, folders, new_members=new_members)
        answers = [keep(row) for row in ("folder-7", "folder-13", "folder-new", None)]
        print(
            f"{new_members:<12} {keep.kind:<8} {len(keep.members):>6}  {answers[0]!s:<9} "
            f"{answers[1]!s:<10} {answers[2]!s:<11} {answers[3]}"
        )


if __name__ == "__main__":
    main()
