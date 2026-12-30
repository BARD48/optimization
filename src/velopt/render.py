"""Writes ``CATALOG.md`` from ``catalog.toml``."""

from __future__ import annotations

from velopt import catalog


def _cell(text: str) -> str:
    return text.replace("|", "\\|").replace("\n", " ").strip()


def _folder(entry: catalog.Technique) -> str:
    return (
        entry.module.replace(".", "/")
        if entry.is_experiment
        else f"src/{entry.module.replace('.', '/')}"
    )


def render_catalog() -> str:
    entries = catalog.load()
    stable = [entry for entry in entries if not entry.is_experiment]
    tried = [entry for entry in entries if entry.is_experiment]
    lines = [
        "# Catalog",
        "",
        "Generated from [catalog.toml](catalog.toml) by `python scripts/render_catalog.py`."
        " Do not edit it by hand.",
        "",
        f"{len(stable)} techniques to use, {len(tried)} experiments that did not earn a"
        " recommendation.",
        "",
        "Every entry has a reference (`baseline.py`), a solution (`optimized.py`), an example, a"
        " benchmark and tests. Run one with `python -m velopt demo <id>`, measure it with"
        " `python -m velopt bench <id> --quick`.",
        "",
    ]
    for domain, members in catalog.by_domain():
        lines += [f"## {domain}", ""]
        usable = [entry for entry in members if not entry.is_experiment]
        if usable:
            lines += [
                "| Technique | Problem | Use it when | Leave it when | Limits | Needs | Tests |",
                "|---|---|---|---|---|---|---|",
            ]
            for entry in usable:
                needs = ", ".join(f"`{n}`" for n in (*entry.requires, *entry.services)) or "nothing"
                cells = (
                    f"[{entry.title}]({_folder(entry)}/README.md)<br>`{entry.id}`",
                    _cell(entry.problem),
                    _cell(entry.use_when),
                    _cell(entry.avoid_when),
                    _cell(entry.limits),
                    needs,
                    f"[tests]({entry.tests})",
                )
                lines.append(f"| {' | '.join(cells)} |")
            lines.append("")
        experiments = [entry for entry in members if entry.is_experiment]
        if experiments:
            lines += ["| Experiment | Idea | What came out |", "|---|---|---|"]
            lines += [
                f"| [{entry.title}]({_folder(entry)}/README.md)<br>`{entry.id}`"
                f" | {_cell(entry.problem)} | {_cell(entry.outcome)} |"
                for entry in experiments
            ]
            lines.append("")
    return "\n".join(lines).rstrip() + "\n"
