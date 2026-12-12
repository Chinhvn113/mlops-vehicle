"""Contract tests run for EVERY module under modules/. A new module must pass these."""

from __future__ import annotations

import importlib
import inspect

import pytest
from PIL import Image

from modules.base import BasePredictor, ModuleSpec
from modules.registry import available_modules, load_predictor, training_parts

MODULES = available_modules()


def test_at_least_two_modules():
    assert "vehicle_yolo11n" in MODULES and "dummy" in MODULES


@pytest.mark.parametrize("module", MODULES)
def test_module_yaml(module):
    spec = ModuleSpec.load(module)
    assert spec.name == module
    assert spec.task and spec.labels and spec.input_size > 0
    assert spec.primary_metric
    assert f"min_{spec.primary_metric}" in spec.gate
    assert {"max_regression", "max_latency_p95_ms"} <= set(spec.gate)


@pytest.mark.parametrize("module", MODULES)
def test_training_functions(module):
    train, evaluate, export = training_parts(module)
    assert list(inspect.signature(train.train).parameters) == ["data_dir", "out_dir", "params"]
    assert list(inspect.signature(evaluate.evaluate).parameters) == ["model_dir", "data_dir", "spec"]
    assert list(inspect.signature(export.export).parameters) == ["weights", "out_dir", "spec"]


@pytest.mark.parametrize("module", MODULES)
def test_predictor_standard_json(module, tmp_path):
    spec = ModuleSpec.load(module)
    importlib.import_module(f"modules.{module}.testing").make_test_artifacts(tmp_path, spec)
    predictor = load_predictor(module, tmp_path, model_version="7")
    assert isinstance(predictor, BasePredictor) and predictor.ready

    image = Image.new("RGB", (640, 480), (90, 120, 150))
    out = predictor.predict(image)
    assert set(out) == {"module", "model_version", "detections", "latency_ms"}
    assert out["module"] == module and out["model_version"] == "7"
    assert isinstance(out["latency_ms"], float) and out["latency_ms"] >= 0
    assert out["detections"], "fake artifacts must yield at least one detection"
    for d in out["detections"]:
        assert set(d) == {"label", "confidence", "bbox"}
        assert d["label"] in spec.labels
        assert 0.0 <= d["confidence"] <= 1.0
        x1, y1, x2, y2 = d["bbox"]
        assert 0 <= x1 < x2 <= 640 and 0 <= y1 < y2 <= 480


@pytest.mark.parametrize("module", MODULES)
def test_predictor_refuses_before_load(module):
    spec = ModuleSpec.load(module)
    cls = importlib.import_module(f"modules.{module}.predictor").Predictor
    with pytest.raises(RuntimeError):
        cls(spec).predict(Image.new("RGB", (32, 32)))


@pytest.mark.parametrize("module", MODULES)
def test_fallback_chain_is_valid(module):
    """`fallback:` (CT retrain method) must name another module and never loop."""
    import yaml

    from modules.base import MODULES_DIR

    seen = [module]
    while True:
        data = yaml.safe_load((MODULES_DIR / seen[-1] / "module.yaml").read_text(encoding="utf-8"))
        nxt = data.get("fallback")
        if not nxt:
            break
        assert nxt in MODULES, f"{seen[-1]}: unknown fallback {nxt}"
        assert nxt not in seen, f"fallback loop: {seen + [nxt]}"
        nxt_spec = yaml.safe_load((MODULES_DIR / nxt / "module.yaml").read_text(encoding="utf-8"))
        assert nxt_spec["task"] == data["task"]
        seen.append(nxt)
