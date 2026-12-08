"""Common interface every AI module implements.

The API, CT pipeline and dashboards only depend on this file. A module is a directory
under ``modules/`` containing ``module.yaml`` plus ``predictor.py`` (serving) and
``train.py`` / ``evaluate.py`` / ``export.py`` (continuous training).

Standard prediction JSON::

    {"module": str, "model_version": str,
     "detections": [{"label": str, "confidence": float, "bbox": [x1, y1, x2, y2]}],
     "latency_ms": float}

``bbox`` is in absolute pixel coordinates of the original image.
"""

from __future__ import annotations

import time
from abc import ABC, abstractmethod
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

import yaml
from PIL import Image

MODULES_DIR = Path(__file__).resolve().parent


@dataclass(frozen=True)
class Detection:
    label: str
    confidence: float
    bbox: list[float]  # [x1, y1, x2, y2] in pixels


@dataclass
class ModuleSpec:
    """Parsed module.yaml."""

    name: str
    task: str
    labels: list[str]
    input_size: int
    primary_metric: str
    gate: dict[str, float]
    train_params: dict[str, Any] = field(default_factory=dict)
    requirements: dict[str, list[str]] = field(default_factory=dict)
    model_file: str | None = "model.onnx"

    @classmethod
    def load(cls, module: str) -> ModuleSpec:
        path = MODULES_DIR / module / "module.yaml"
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
        return cls(
            name=data["name"],
            task=data["task"],
            labels=list(data["labels"]),
            input_size=int(data["input_size"]),
            primary_metric=data["primary_metric"],
            gate={k: float(v) for k, v in data["gate"].items()},
            train_params=data.get("train_params", {}) or {},
            requirements=data.get("requirements", {}) or {},
            model_file=data.get("model_file", "model.onnx"),
        )

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class BasePredictor(ABC):
    """Serving-side contract. Subclasses implement ``load`` and ``infer``."""

    def __init__(self, spec: ModuleSpec, model_version: str = "unknown") -> None:
        self.spec = spec
        self.model_version = model_version
        self.ready = False

    @abstractmethod
    def load(self, model_dir: Path) -> None:
        """Load model artifacts from ``model_dir``. Must set ``self.ready = True``."""

    @abstractmethod
    def infer(self, image: Image.Image) -> list[Detection]:
        """Run inference on an RGB PIL image."""

    def predict(self, image: Image.Image) -> dict[str, Any]:
        """Return the standard prediction JSON. Do not override."""
        if not self.ready:
            raise RuntimeError("predictor not loaded")
        start = time.perf_counter()
        detections = self.infer(image.convert("RGB"))
        latency_ms = (time.perf_counter() - start) * 1000.0
        return {
            "module": self.spec.name,
            "model_version": self.model_version,
            "detections": [
                {
                    "label": d.label,
                    "confidence": round(float(d.confidence), 4),
                    "bbox": [round(float(v), 1) for v in d.bbox],
                }
                for d in detections
            ],
            "latency_ms": round(latency_ms, 2),
        }
