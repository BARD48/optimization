"""Four notes for a message of 200 characters, the most important one last."""

from __future__ import annotations

from velopt.serialization.whole_items import PackItem, pack_whole
from velopt.serialization.whole_items.baseline import join_and_cut

NOTES = [
    PackItem("history", "The pump was replaced two years ago and has been serviced since. " * 2),
    PackItem("log", "12:00 ok\n" * 40),
    PackItem("contact", "Call Ada, extension 12.", priority=1),
    PackItem("warning", "Close valve B before you open the pump!", priority=2),
]


def main() -> None:
    for name, packed in (
        ("join, then cut", join_and_cut(NOTES, 200, separator="\n")),
        ("whole items by priority", pack_whole(NOTES, 200, separator="\n")),
        (
            "... and cut what is too large",
            pack_whole(NOTES, 200, separator="\n", cut_mark=" [cut]"),
        ),
    ):
        print(f"--- {name}: {len(packed.text)} characters")
        print(packed.text)
        print(f"    whole: {', '.join(packed.whole)}; not mentioned: {len(packed.unnamed)}\n")


if __name__ == "__main__":
    main()
