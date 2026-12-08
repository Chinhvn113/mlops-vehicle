from __future__ import annotations

import json
from pathlib import Path

from modules.base import ModuleSpec


def make_test_artifacts(model_dir: Path, spec: ModuleSpec) -> None:
    Path(model_dir).mkdir(parents=True, exist_ok=True)
    (Path(model_dir) / (spec.model_file or "dummy.json")).write_text(json.dumps({"confidence": 0.5}))
