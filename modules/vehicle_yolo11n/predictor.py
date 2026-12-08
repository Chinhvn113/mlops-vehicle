"""ONNX Runtime CPU predictor for a YOLO11 detection model (no torch needed).

Exported YOLO11 detect models output ``(1, 4 + num_classes, num_anchors)``: rows 0-3 are
``cx, cy, w, h`` in letterboxed input pixels, the remaining rows are per-class scores
(already sigmoid-activated). NMS is not part of the graph, so it is done here.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
from PIL import Image

from modules.base import BasePredictor, Detection

CONF_THRESHOLD = 0.25
IOU_THRESHOLD = 0.45
MAX_DETECTIONS = 100


def letterbox(image: Image.Image, size: int) -> tuple[np.ndarray, float, tuple[int, int]]:
    """Resize keeping aspect ratio, pad to ``size`` x ``size`` with grey (114)."""
    w, h = image.size
    scale = min(size / w, size / h)
    nw, nh = max(1, round(w * scale)), max(1, round(h * scale))
    resized = image.resize((nw, nh), Image.BILINEAR)
    canvas = Image.new("RGB", (size, size), (114, 114, 114))
    pad = ((size - nw) // 2, (size - nh) // 2)
    canvas.paste(resized, pad)
    arr = np.asarray(canvas, dtype=np.float32) / 255.0
    arr = arr.transpose(2, 0, 1)[None]  # 1x3xHxW
    return np.ascontiguousarray(arr), scale, pad


def nms(boxes: np.ndarray, scores: np.ndarray, iou_threshold: float) -> list[int]:
    """Plain greedy NMS. ``boxes`` is Nx4 xyxy."""
    x1, y1, x2, y2 = boxes.T
    areas = np.clip(x2 - x1, 0, None) * np.clip(y2 - y1, 0, None)
    order = scores.argsort()[::-1]
    keep: list[int] = []
    while order.size:
        i = int(order[0])
        keep.append(i)
        xx1 = np.maximum(x1[i], x1[order[1:]])
        yy1 = np.maximum(y1[i], y1[order[1:]])
        xx2 = np.minimum(x2[i], x2[order[1:]])
        yy2 = np.minimum(y2[i], y2[order[1:]])
        inter = np.clip(xx2 - xx1, 0, None) * np.clip(yy2 - yy1, 0, None)
        iou = inter / (areas[i] + areas[order[1:]] - inter + 1e-9)
        order = order[1:][iou <= iou_threshold]
    return keep


def postprocess(
    output: np.ndarray,
    labels: list[str],
    scale: float,
    pad: tuple[float, float],
    orig_size: tuple[int, int],
    conf_threshold: float = CONF_THRESHOLD,
    iou_threshold: float = IOU_THRESHOLD,
) -> list[Detection]:
    preds = output[0]
    if preds.shape[0] != 4 + len(labels):  # tolerate (anchors, 4+nc) layout
        preds = preds.T
    if preds.shape[0] != 4 + len(labels):
        raise ValueError(f"unexpected ONNX output shape {output.shape} for {len(labels)} classes")
    preds = preds.T  # anchors x (4+nc)
    class_scores = preds[:, 4:]
    class_ids = class_scores.argmax(axis=1)
    confidences = class_scores[np.arange(len(class_ids)), class_ids]
    mask = confidences >= conf_threshold
    if not mask.any():
        return []
    boxes_cxcywh, confidences, class_ids = preds[mask, :4], confidences[mask], class_ids[mask]

    cx, cy, bw, bh = boxes_cxcywh.T
    boxes = np.stack([cx - bw / 2, cy - bh / 2, cx + bw / 2, cy + bh / 2], axis=1)
    boxes[:, [0, 2]] = (boxes[:, [0, 2]] - pad[0]) / scale
    boxes[:, [1, 3]] = (boxes[:, [1, 3]] - pad[1]) / scale
    w, h = orig_size
    boxes[:, [0, 2]] = boxes[:, [0, 2]].clip(0, w)
    boxes[:, [1, 3]] = boxes[:, [1, 3]].clip(0, h)

    # Class-aware NMS: offset boxes per class so different classes never suppress each other.
    offsets = class_ids[:, None].astype(np.float32) * 10_000.0
    keep = nms(boxes + offsets, confidences, iou_threshold)[:MAX_DETECTIONS]
    return [
        Detection(label=labels[int(class_ids[i])], confidence=float(confidences[i]), bbox=boxes[i].tolist())
        for i in keep
    ]


class Predictor(BasePredictor):
    def load(self, model_dir: Path) -> None:
        import onnxruntime as ort

        model_path = Path(model_dir) / (self.spec.model_file or "model.onnx")
        if not model_path.is_file():
            raise FileNotFoundError(f"model not found: {model_path}")
        opts = ort.SessionOptions()
        opts.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
        self.session = ort.InferenceSession(str(model_path), opts, providers=["CPUExecutionProvider"])
        self.input_name = self.session.get_inputs()[0].name
        shape = self.session.get_inputs()[0].shape
        self.input_size = int(shape[2]) if isinstance(shape[2], int) else self.spec.input_size
        # warm-up so the first real request is not slow and readiness means "can serve"
        self.session.run(
            None, {self.input_name: np.zeros((1, 3, self.input_size, self.input_size), np.float32)}
        )
        self.ready = True

    def infer(self, image: Image.Image) -> list[Detection]:
        tensor, scale, pad = letterbox(image, self.input_size)
        output = self.session.run(None, {self.input_name: tensor})[0]
        return postprocess(output, self.spec.labels, scale, pad, image.size)
