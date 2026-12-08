from __future__ import annotations

import shutil
from pathlib import Path

from modules.base import ModuleSpec


def export(weights: Path, out_dir: Path, spec: ModuleSpec) -> Path:
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    target = out_dir / (spec.model_file or "dummy.json")
    shutil.copyfile(weights, target)
    return target
