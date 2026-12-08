"""Contract-test helper: a tiny fake ONNX model with the real YOLO11 I/O layout.

Output ``(1, 4 + nc, A)`` with one confident ``car`` box in the image centre.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np

from modules.base import ModuleSpec


def make_test_artifacts(model_dir: Path, spec: ModuleSpec) -> None:
    import onnx
    from onnx import TensorProto, helper, numpy_helper

    size, nc, anchors = spec.input_size, len(spec.labels), 8
    const = np.zeros((1, 4 + nc, anchors), dtype=np.float32)
    const[0, :4, 0] = [size / 2, size / 2, size / 4, size / 4]
    const[0, 4 + spec.labels.index("car"), 0] = 0.9
    const[0, :4, 1] = [size / 2 + 2, size / 2, size / 4, size / 4]  # overlapping duplicate -> NMS
    const[0, 4 + spec.labels.index("car"), 1] = 0.6

    nodes = [
        helper.make_node("ReduceMean", ["images"], ["mean"], keepdims=0),
        helper.make_node("Mul", ["mean", "zero"], ["zeroed"]),
        helper.make_node("Add", ["preds", "zeroed"], ["output0"]),
    ]
    graph = helper.make_graph(
        nodes,
        "fake_yolo",
        [helper.make_tensor_value_info("images", TensorProto.FLOAT, [1, 3, size, size])],
        [helper.make_tensor_value_info("output0", TensorProto.FLOAT, [1, 4 + nc, anchors])],
        initializer=[
            numpy_helper.from_array(const, "preds"),
            numpy_helper.from_array(np.array(0.0, dtype=np.float32), "zero"),
        ],
    )
    model = helper.make_model(graph, opset_imports=[helper.make_opsetid("", 17)])
    model.ir_version = 8
    Path(model_dir).mkdir(parents=True, exist_ok=True)
    onnx.save(model, str(Path(model_dir) / (spec.model_file or "model.onnx")))
