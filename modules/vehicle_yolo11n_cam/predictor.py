"""Same code as vehicle_yolo11n (fine-tune); only module.yaml differs: one fixed camera, 640 px."""

from modules.vehicle_yolo11n.predictor import Predictor

__all__ = ["Predictor"]
