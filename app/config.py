from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Settings:
    active_module: str
    model_version: str
    model_dir: Path
    api_key: str
    max_upload_bytes: int
    git_sha: str

    @classmethod
    def from_env(cls) -> Settings:
        return cls(
            active_module=os.environ.get("ACTIVE_MODULE", "vehicle_yolo11n"),
            model_version=os.environ.get("MODEL_VERSION", "unknown"),
            model_dir=Path(os.environ.get("MODEL_DIR", "/app/model")),
            api_key=os.environ.get("API_KEY", ""),
            max_upload_bytes=int(os.environ.get("MAX_UPLOAD_BYTES", str(5 * 1024 * 1024))),
            git_sha=os.environ.get("GIT_SHA", "unknown"),
        )
