"""Evaluate the *exported* ONNX model (what is actually served) on the fixed test split.

Contract: ``evaluate(model_dir, data_dir, spec) -> dict`` and writes ``metrics.json``
into ``model_dir``. Keys: map50, map50_95, precision, recall, latency_p50_ms,
latency_p95_ms, test_images.
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
from PIL import Image

from modules.base import ModuleSpec


def measure_latency(model_dir: Path, image_dir: Path, spec: ModuleSpec, limit: int = 50) -> dict[str, float]:
    from modules.vehicle_yolo11n.predictor import Predictor

    predictor = Predictor(spec)
    predictor.load(model_dir)
    times = []
    for path in sorted(image_dir.glob("*.jpg"))[:limit]:
        with Image.open(path) as img:
            times.append(predictor.predict(img)["latency_ms"])
    if not times:
        return {"latency_p50_ms": 0.0, "latency_p95_ms": 0.0}
    return {
        "latency_p50_ms": float(np.percentile(times, 50)),
        "latency_p95_ms": float(np.percentile(times, 95)),
    }


def evaluate(model_dir: Path, data_dir: Path, spec: ModuleSpec) -> dict[str, float]:
    from ultralytics import YOLO

    model_dir, data_dir = Path(model_dir), Path(data_dir)
    model_path = model_dir / (spec.model_file or "model.onnx")
    results = YOLO(str(model_path), task="detect").val(
        data=str(data_dir / "data.yaml"),
        split="test",
        imgsz=spec.input_size,
        batch=1,
        device="cpu",
        plots=False,
        verbose=False,
        project=str((model_dir / "_val").resolve()),
        name="val",
        exist_ok=True,
    )
    test_images = sorted((data_dir / "images" / "test").glob("*.jpg"))
    metrics = {
        "map50": float(results.box.map50),
        "map50_95": float(results.box.map),
        "precision": float(results.box.mp),
        "recall": float(results.box.mr),
        "test_images": float(len(test_images)),
    }
    metrics.update(measure_latency(model_dir, data_dir / "images" / "test", spec))
    (model_dir / "metrics.json").write_text(json.dumps(metrics, indent=2), encoding="utf-8")
    return metrics
