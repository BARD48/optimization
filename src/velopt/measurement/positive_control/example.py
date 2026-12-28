"""A nightly search for unprotected files, before and after somebody breaks it."""

from __future__ import annotations

from velopt.measurement.positive_control import ControlledProbe, ProbeResult


def _show(title: str, result: ProbeResult[str]) -> None:
    verdict = {True: "clean", False: "something is there:", None: "INVALID:"}[result.clean]
    print(f"{title}: {verdict} {', '.join(result.findings)}{result.reason}")


def main() -> None:
    files = {"report.txt": "private", "notes.txt": "private"}
    wanted = "public"

    def plant() -> str:
        files["control-7f3a.txt"] = "public"
        return "control-7f3a.txt"

    probe = ControlledProbe(
        lambda: [name for name, access in files.items() if access == wanted],
        plant=plant,
        remove=files.pop,
        is_planted=lambda name, planted: name == planted,
    )
    _show("all files private", probe.run())
    files["salaries.txt"] = "public"
    _show("one file public", probe.run())
    wanted = "world-readable"  # the storage renamed its access levels
    _show("the search is broken", probe.run())
    print("without the planted file the last line would have said: clean")
    print("files left behind by the control:", [n for n in files if n.startswith("control")])


if __name__ == "__main__":
    main()
