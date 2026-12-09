"""No training: returns the COCO-pretrained weights (downloaded by Ultralytics on first use).

Same contract as other modules, so CT runs evaluate -> gate -> register unchanged.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any


def train(data_dir: Path, out_dir: Path, params: dict[str, Any]) -> Path:
    from ultralytics import YOLO

    Path(out_dir).mkdir(parents=True, exist_ok=True)
    model = YOLO(params.get("base_weights", "yolo11n.pt"))  # downloads if missing
    weights = Path(out_dir) / "pretrained.pt"
    model.save(str(weights))
    return weights
