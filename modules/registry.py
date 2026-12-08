"""Discover and load modules by name (no core code changes when adding a module)."""

from __future__ import annotations

import importlib
from pathlib import Path
from types import ModuleType

from modules.base import MODULES_DIR, BasePredictor, ModuleSpec


def available_modules() -> list[str]:
    return sorted(p.parent.name for p in MODULES_DIR.glob("*/module.yaml"))


def _import(module: str, part: str) -> ModuleType:
    if module not in available_modules():
        raise ValueError(f"unknown module {module!r}; available: {available_modules()}")
    return importlib.import_module(f"modules.{module}.{part}")


def load_predictor(module: str, model_dir: Path | None, model_version: str = "unknown") -> BasePredictor:
    spec = ModuleSpec.load(module)
    predictor_cls = _import(module, "predictor").Predictor
    predictor: BasePredictor = predictor_cls(spec, model_version=model_version)
    predictor.load(Path(model_dir) if model_dir else Path("."))
    return predictor


def training_parts(module: str) -> tuple[ModuleType, ModuleType, ModuleType]:
    """Return (train, evaluate, export) python modules for CT."""
    return _import(module, "train"), _import(module, "evaluate"), _import(module, "export")
