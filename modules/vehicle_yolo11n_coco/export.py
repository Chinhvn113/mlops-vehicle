"""Export the 80-class COCO model to ONNX and slice the output to the module's classes.

Output ``(1, 4 + 80, A)`` -> Gather on axis 1 with ``[0, 1, 2, 3] + [4 + id for id in coco_class_ids]``
-> ``(1, 4 + 5, A)``, same layout as a 5-class model. ONNX metadata ``names`` is rewritten,
so Ultralytics validation and our predictor treat it as a native 5-class model.
"""

from __future__ import annotations

from pathlib import Path

import yaml

from modules.base import MODULES_DIR, ModuleSpec


def coco_ids(spec: ModuleSpec) -> list[int]:
    data = yaml.safe_load((MODULES_DIR / spec.name / "module.yaml").read_text(encoding="utf-8"))
    ids = [int(i) for i in data["coco_class_ids"]]
    if len(ids) != len(spec.labels):
        raise ValueError("coco_class_ids and labels must have the same length")
    return ids


def slice_classes(src: Path, dst: Path, spec: ModuleSpec) -> Path:
    import numpy as np
    import onnx
    from onnx import helper, numpy_helper

    model = onnx.load(str(src))
    graph = model.graph
    out = graph.output[0]
    n_anchors = out.type.tensor_type.shape.dim[2].dim_value
    raw = out.name + "_coco80"
    for node in graph.node:  # rename the producer of the original output
        node.output[:] = [raw if o == out.name else o for o in node.output]
    keep = np.array([0, 1, 2, 3] + [4 + i for i in coco_ids(spec)], dtype=np.int64)
    graph.initializer.append(numpy_helper.from_array(keep, "vehicle_class_rows"))
    graph.node.append(helper.make_node("Gather", [raw, "vehicle_class_rows"], [out.name], axis=1))
    graph.output.remove(out)
    graph.output.append(
        helper.make_tensor_value_info(out.name, onnx.TensorProto.FLOAT, [1, 4 + len(spec.labels), n_anchors])
    )
    names = {i: label for i, label in enumerate(spec.labels)}
    for prop in model.metadata_props:
        if prop.key == "names":
            prop.value = str(names)
        if prop.key == "description":
            prop.value = f"{spec.name}: COCO-pretrained, sliced to {spec.labels}"
    onnx.checker.check_model(model)
    dst.parent.mkdir(parents=True, exist_ok=True)
    onnx.save(model, str(dst))
    return dst


def export(weights: Path, out_dir: Path, spec: ModuleSpec) -> Path:
    from ultralytics import YOLO

    produced = YOLO(str(weights)).export(
        format="onnx", imgsz=spec.input_size, opset=17, simplify=True, dynamic=False, nms=False
    )
    return slice_classes(Path(produced), Path(out_dir) / (spec.model_file or "model.onnx"), spec)
