"""Serving is identical to vehicle_yolo11n: the exported graph already has the 5-class layout."""

from modules.vehicle_yolo11n.predictor import Predictor

__all__ = ["Predictor"]
