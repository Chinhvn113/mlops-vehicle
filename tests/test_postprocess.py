import numpy as np
from PIL import Image

from modules.vehicle_yolo11n.predictor import letterbox, nms, postprocess

LABELS = ["bicycle", "car", "motorcycle", "bus", "truck"]


def test_letterbox_shape_and_padding():
    arr, scale, pad = letterbox(Image.new("RGB", (800, 400)), 416)
    assert arr.shape == (1, 3, 416, 416) and arr.dtype == np.float32
    assert scale == 416 / 800
    assert pad == (0, 104)


def test_nms_suppresses_overlap():
    boxes = np.array([[0, 0, 10, 10], [1, 1, 10, 10], [50, 50, 60, 60]], dtype=np.float32)
    scores = np.array([0.9, 0.8, 0.7])
    assert nms(boxes, scores, 0.45) == [0, 2]


def test_postprocess_maps_back_to_original_pixels():
    # original 800x400 -> scale 0.52, pad_y 104. A box centred in the original image:
    out = np.zeros((1, 9, 3), dtype=np.float32)
    out[0, :4, 0] = [208, 208, 104, 52]  # cx, cy, w, h in letterboxed pixels
    out[0, 4 + 1, 0] = 0.8  # car
    out[0, 4 + 4, 1] = 0.1  # below threshold
    dets = postprocess(out, LABELS, 416 / 800, (0, 104), (800, 400))
    assert len(dets) == 1 and dets[0].label == "car"
    x1, y1, x2, y2 = dets[0].bbox
    assert np.allclose([x1, y1, x2, y2], [300, 150, 500, 250], atol=0.5)


def test_postprocess_transposed_layout():
    out = np.zeros((1, 3, 9), dtype=np.float32)
    out[0, 0, :4] = [208, 208, 104, 52]
    out[0, 0, 4 + 3] = 0.9
    dets = postprocess(out, LABELS, 416 / 800, (0, 104), (800, 400))
    assert [d.label for d in dets] == ["bus"]
