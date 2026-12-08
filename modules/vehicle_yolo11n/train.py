"""Fine-tune YOLO11n on the vehicle dataset (CPU friendly).

Contract: ``train(data_dir, out_dir, params) -> Path`` returns the trained weights file.
Per-epoch metrics are logged to the active MLflow run (the CT pipeline owns the run).
"""

from __future__ import annotations

import csv
from pathlib import Path
from typing import Any


def _log_epoch_metrics(results_csv: Path) -> None:
    try:
        import mlflow
    except ImportError:  # pragma: no cover
        return
    if mlflow.active_run() is None or not results_csv.is_file():
        return
    with results_csv.open(newline="", encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            row = {k.strip(): v for k, v in row.items()}
            step = int(float(row.get("epoch", 0)))
            for key, value in row.items():
                if key == "epoch" or value in (None, ""):
                    continue
                name = "train_" + key.replace("(B)", "").replace("/", "_").replace(":", "_")
                try:
                    mlflow.log_metric(name, float(value), step=step)
                except ValueError:
                    continue


def train(data_dir: Path, out_dir: Path, params: dict[str, Any]) -> Path:
    from ultralytics import YOLO, settings

    # The CT pipeline manages MLflow itself; stop Ultralytics opening its own runs.
    settings.update({"mlflow": False, "tensorboard": False, "wandb": False, "clearml": False, "comet": False})

    data_yaml = Path(data_dir) / "data.yaml"
    if not data_yaml.is_file():
        raise FileNotFoundError(f"{data_yaml} missing; run `make data` first")

    model = YOLO(params.get("base_weights", "yolo11n.pt"))
    model.train(
        data=str(data_yaml),
        epochs=int(params.get("epochs", 15)),
        imgsz=int(params.get("imgsz", 416)),
        batch=int(params.get("batch", 16)),
        seed=int(params.get("seed", 42)),
        deterministic=True,
        workers=int(params.get("workers", 2)),
        patience=int(params.get("patience", 0)),
        device="cpu",
        project=str(Path(out_dir).resolve()),
        name="train",
        exist_ok=True,
        plots=False,
        verbose=False,
    )
    run_dir = Path(out_dir).resolve() / "train"
    _log_epoch_metrics(run_dir / "results.csv")
    weights = run_dir / "weights" / "best.pt"
    if not weights.is_file():
        weights = run_dir / "weights" / "last.pt"
    return weights
