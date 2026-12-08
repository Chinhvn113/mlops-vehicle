"""Lint Helm charts and Ansible content when they exist; skip cleanly otherwise (cross-platform)."""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def run(cmd: list[str]) -> int:
    print("+", " ".join(cmd), flush=True)
    return subprocess.call(cmd, cwd=ROOT)


def main() -> int:
    failures = 0
    charts = sorted(p.parent for p in (ROOT / "deploy" / "helm").glob("*/Chart.yaml"))
    if charts:
        if not shutil.which("helm"):
            print("helm not installed: run make setup")
            return 1
        for chart in charts:
            failures += run(["helm", "lint", str(chart.relative_to(ROOT))]) != 0
    else:
        print("helm lint: no charts yet, skipped")

    playbooks = sorted((ROOT / "ansible").glob("*.yml"))
    playbooks = [p for p in playbooks if p.name != "requirements.yml"]
    if playbooks:
        wrapper = (
            ["powershell", "-NoProfile", "-File", "scripts/ansible.ps1"]
            if sys.platform == "win32"
            else [
                "bash",
                "scripts/ansible.sh",
            ]
        )
        failures += run([*wrapper, "ansible-lint", "ansible/"]) != 0
    else:
        print("ansible-lint: no playbooks yet, skipped")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
