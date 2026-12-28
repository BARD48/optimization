"""Three jobs get private copies of one template; a new version makes a new template."""

from __future__ import annotations

import tempfile
from pathlib import Path

from experiments.reliability.template_copy import TemplateStore


def main() -> None:
    def build(folder: Path) -> None:
        print("  initialising")
        (folder / "settings.ini").write_text("theme = plain\n")
        (folder / "cache").mkdir()
        (folder / "cache" / "index").write_bytes(bytes(1000))

    with tempfile.TemporaryDirectory() as root:
        for version in ("1.0", "1.0", "1.1"):
            print(f"a process with version {version}")
            with TemplateStore(root, build, version=version) as store:
                for job in range(3):
                    with store.copy() as folder:
                        settings = folder / "settings.ini"
                        clean = settings.read_text() == "theme = plain\n"
                        settings.write_text("theme = changed by the job\n")
                        print(f"  job {job} finds a clean folder: {clean}")
        left = [path.name for path in Path(root, "jobs").iterdir()]
        print(f"left behind by the jobs: {left}")


if __name__ == "__main__":
    main()
