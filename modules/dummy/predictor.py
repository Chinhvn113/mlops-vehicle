"""Returns a fixed detection in the centre of the image. No model weights required."""

from __future__ import annotations

import json
from pathlib import Path

from PIL import Image

from modules.base import BasePredictor, Detection


class Predictor(BasePredictor):
    def load(self, model_dir: Path) -> None:
        cfg_path = Path(model_dir) / (self.spec.model_file or "dummy.json")
        cfg = json.loads(cfg_path.read_text(encoding="utf-8")) if cfg_path.is_file() else {}
        self.confidence = float(cfg.get("confidence", 0.5))
        self.ready = True

    def infer(self, image: Image.Image) -> list[Detection]:
        w, h = image.size
        return [
            Detection(
                label=self.spec.labels[0],
                confidence=self.confidence,
                bbox=[w / 4, h / 4, 3 * w / 4, 3 * h / 4],
            )
        ]
