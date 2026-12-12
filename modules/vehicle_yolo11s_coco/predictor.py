"""Same code as vehicle_yolo11n_coco; only module.yaml differs (base weights yolo11s.pt)."""

from modules.vehicle_yolo11n.predictor import Predictor

__all__ = ["Predictor"]
