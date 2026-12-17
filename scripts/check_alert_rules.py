"""promtool check + unit tests for both alert rule sets, in the pinned Prometheus image.

- deploy/prometheus/alerts.yml (compose stack) with deploy/prometheus/alerts_test.yml
- the k3s rules embedded in deploy/monitoring/prometheus.yaml (Helm values) with
  deploy/monitoring/alerts_test.yml

Files are streamed into the container as a tar archive, so no volume mount is needed
(works with Docker Desktop from WSL as well). DOCKER=docker.exe to override the binary.
"""

from __future__ import annotations

import io
import os
import subprocess
import sys
import tarfile
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
IMAGE = "prom/prometheus:v3.16.0@sha256:e04987641b57704f408e31f6373ba4138ecf27cb4a165d24aabb6c38fddd0f06"


def k8s_rules() -> str:
    values = yaml.safe_load((ROOT / "deploy/monitoring/prometheus.yaml").read_text(encoding="utf-8"))
    return yaml.safe_dump(values["serverFiles"]["alerting_rules.yml"], sort_keys=False)


def bundle() -> bytes:
    files = {
        "prometheus/alerts.yml": (ROOT / "deploy/prometheus/alerts.yml").read_bytes(),
        "prometheus/alerts_test.yml": (ROOT / "deploy/prometheus/alerts_test.yml").read_bytes(),
        "monitoring/alerting_rules.yml": k8s_rules().encode(),
        "monitoring/alerts_test.yml": (ROOT / "deploy/monitoring/alerts_test.yml").read_bytes(),
    }
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w") as tar:
        for name, data in files.items():
            info = tarfile.TarInfo(name)
            info.size = len(data)
            info.mode = 0o644
            tar.addfile(info, io.BytesIO(data))
    return buf.getvalue()


SCRIPT = """set -e
mkdir -p /tmp/w && cd /tmp/w && tar xf -
promtool check rules prometheus/alerts.yml monitoring/alerting_rules.yml
promtool test rules prometheus/alerts_test.yml monitoring/alerts_test.yml
"""


def main() -> int:
    docker = os.environ.get("DOCKER", "docker")
    cmd = [docker, "run", "--rm", "-i", "--entrypoint", "sh", IMAGE, "-c", SCRIPT]
    return subprocess.run(cmd, input=bundle(), check=False).returncode  # noqa: S603


if __name__ == "__main__":
    sys.exit(main())
