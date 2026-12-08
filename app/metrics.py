"""Prometheus metrics. Names are module-agnostic so dashboards work for any module."""

from __future__ import annotations

from prometheus_client import Counter, Gauge, Histogram

REQUESTS = Counter("api_requests_total", "HTTP requests", ["endpoint", "method", "status"])
REQUEST_LATENCY = Histogram(
    "api_request_latency_seconds",
    "End-to-end request latency",
    ["endpoint"],
    buckets=(0.01, 0.025, 0.05, 0.1, 0.2, 0.3, 0.5, 0.75, 1, 1.5, 2, 3, 5),
)
INFERENCE_LATENCY = Histogram(
    "model_inference_latency_seconds",
    "Model inference latency",
    buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.15, 0.2, 0.3, 0.5, 1, 2),
)
PREDICTIONS = Counter("model_predictions_total", "Images scored")
EMPTY_PREDICTIONS = Counter("model_empty_predictions_total", "Images with zero detections")
DETECTIONS = Counter("model_detections_total", "Detections by label", ["label"])
TOP_CONFIDENCE = Histogram(
    "model_top_confidence",
    "Highest detection confidence per image (0 when nothing detected)",
    buckets=(0.0, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0),
)
IMAGE_BRIGHTNESS = Histogram(
    "input_image_brightness",
    "Mean luminance of input images in [0,1] (input drift signal)",
    buckets=(0.05, 0.1, 0.15, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0),
)
IMAGE_SHARPNESS = Histogram(
    "input_image_sharpness",
    "Mean absolute gradient of the grey image (low = blurry; input drift signal)",
    buckets=(1, 2, 3, 4, 5, 7.5, 10, 15, 20, 30, 50),
)
MODEL_INFO = Gauge("model_info", "Active module and model version", ["module", "model_version"])
MODEL_READY = Gauge("model_ready", "1 when the model is loaded and warmed up")
