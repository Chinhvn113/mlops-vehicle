"""The class-slicing export must turn an 80-class head into the 5-class layout, picking the right rows."""

import numpy as np
import onnx
import onnxruntime as ort
from onnx import TensorProto, helper, numpy_helper

from modules.base import ModuleSpec
from modules.vehicle_yolo11n_coco.export import coco_ids, slice_classes


def _fake_coco_model(path, size=32, anchors=6):
    preds = np.zeros((1, 84, anchors), dtype=np.float32)
    preds[0, :4, 0] = [16, 16, 8, 8]
    preds[0, 4 + 2, 0] = 0.9  # COCO id 2 = car
    preds[0, 4 + 0, 1] = 0.8  # COCO id 0 = person (must disappear)
    nodes = [
        helper.make_node("ReduceMean", ["images"], ["m"], keepdims=0),
        helper.make_node("Mul", ["m", "zero"], ["z"]),
        helper.make_node("Add", ["preds", "z"], ["output0"]),
    ]
    g = helper.make_graph(
        nodes,
        "coco",
        [helper.make_tensor_value_info("images", TensorProto.FLOAT, [1, 3, size, size])],
        [helper.make_tensor_value_info("output0", TensorProto.FLOAT, [1, 84, anchors])],
        initializer=[
            numpy_helper.from_array(preds, "preds"),
            numpy_helper.from_array(np.array(0.0, np.float32), "zero"),
        ],
    )
    m = helper.make_model(g, opset_imports=[helper.make_opsetid("", 17)])
    m.ir_version = 8
    m.metadata_props.add(key="names", value=str({i: f"c{i}" for i in range(80)}))
    onnx.save(m, str(path))


def test_slice_keeps_vehicle_rows(tmp_path):
    spec = ModuleSpec.load("vehicle_yolo11n_coco")
    assert coco_ids(spec) == [1, 2, 3, 5, 7]
    _fake_coco_model(tmp_path / "coco.onnx")
    out = slice_classes(tmp_path / "coco.onnx", tmp_path / "model.onnx", spec)
    s = ort.InferenceSession(str(out))
    y = s.run(None, {"images": np.zeros((1, 3, 32, 32), np.float32)})[0]
    assert y.shape == (1, 9, 6)
    assert y[0, 4 + spec.labels.index("car"), 0] == np.float32(0.9)
    assert y[0, 4:, 1].max() == 0.0  # person score dropped
    names = {p.key: p.value for p in onnx.load(str(out)).metadata_props}["names"]
    assert "truck" in names and "c0" not in names
