"""Export trained weights to ONNX. Contract: ``export(weights, out_dir, spec) -> Path``."""

from __future__ import annotations

import shutil
from pathlib import Path

from modules.base import ModuleSpec


def export(weights: Path, out_dir: Path, spec: ModuleSpec) -> Path:
    from ultralytics import YOLO

    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    produced = YOLO(str(weights)).export(
        format="onnx", imgsz=spec.input_size, opset=17, simplify=True, dynamic=False, nms=False
    )
    target = out_dir / (spec.model_file or "model.onnx")
    shutil.copyfile(produced, target)
    return target
