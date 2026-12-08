from __future__ import annotations

import json
from pathlib import Path

from modules.base import ModuleSpec


def evaluate(model_dir: Path, data_dir: Path, spec: ModuleSpec) -> dict[str, float]:
    metrics = {
        "map50": 0.0,
        "map50_95": 0.0,
        "precision": 0.0,
        "recall": 0.0,
        "latency_p50_ms": 0.1,
        "latency_p95_ms": 0.1,
        "test_images": 0.0,
    }
    (Path(model_dir) / "metrics.json").write_text(json.dumps(metrics, indent=2), encoding="utf-8")
    return metrics
