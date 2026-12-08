"""Trivial 'training': writes a config file. Same contract as real modules."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any


def train(data_dir: Path, out_dir: Path, params: dict[str, Any]) -> Path:
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    weights = out_dir / "dummy_weights.json"
    weights.write_text(json.dumps({"confidence": float(params.get("confidence", 0.5))}), encoding="utf-8")
    return weights
