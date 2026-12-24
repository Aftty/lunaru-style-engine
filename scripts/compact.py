"""Compress pinned Kaloscope weights while retaining float32 operator interfaces."""

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
import onnx
from onnx import helper as h
from onnx import numpy_helper as nh

# Standalone build tool: no Pillow, torch, training data or LSE installation.
# tests/test_compact.py checks these pins against the inference registry.
MODEL_SHA256 = "b50ab39b8986a2da9c4070226fb7f1009a34896ddf3c316156a84c64b0433219"
EXPECTED = {
    "fp16": "1fea1dc7f012e3c3f4613f80c9264b27a28959ad92f66c468d00f96e58f67755",
    "int8": "9fbc1f83e503000e0da4430a2ef67729721bd705984c5dac7f529b94dce0eb91",
}


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def pack(model, kind):
    """Encode large float matrices in place, preserving an FP32 compute graph.

    Use symmetric dimension-zero scales for INT8. Scales and tiny float
    tensors stay in FP32. Runtime providers may expand the weights at load.
    """
    if kind not in ("int8", "fp16"):
        raise ValueError("unknown storage type")
    nodes = []
    scales = []
    for i, t in enumerate(model.graph.initializer):
        if (
            t.data_type != onnx.TensorProto.FLOAT
            or len(t.dims) < 2
            or len(t.raw_data) < 4096
        ):
            continue
        w = nh.to_array(t)
        if not np.isfinite(w).all():
            raise ValueError("nonfinite matrix")
        name = t.name
        packed = f"lse_{i}"
        if kind == "fp16":
            a = w.astype(np.float16)
            if not np.isfinite(a).all():
                raise ValueError("FP16 overflow")
            nodes.append(
                h.make_node("Cast", [packed], [name], to=onnx.TensorProto.FLOAT)
            )
        else:
            flat = w.reshape(len(w), -1)
            scale = np.maximum(np.max(np.abs(flat), axis=1) / 127, 1e-12)
            a = (
                np.rint(flat / scale[:, None])
                .clip(-127, 127)
                .astype(np.int8)
                .reshape(w.shape)
            )
            scales.append(nh.from_array(scale, packed + "_scale"))
            nodes.append(
                h.make_node(
                    "DequantizeLinear", [packed, packed + "_scale"], [name], axis=0
                )
            )
        t.CopyFrom(nh.from_array(a, packed))
    model.graph.initializer.extend(scales)
    for node in reversed(nodes):
        model.graph.node.insert(0, node)
    return model


def convert(src, out, kind):
    if digest(src) != MODEL_SHA256:
        raise ValueError("expected original Kaloscope 2.0")
    if out.exists():
        raise FileExistsError(out)
    model = pack(onnx.load(src), kind)
    encoded = model.SerializeToString()
    fingerprint = hashlib.sha256(encoded).hexdigest()
    if fingerprint != EXPECTED[kind]:
        raise ValueError(
            "Output SHA-256 mismatch; check Python, NumPy, ONNX and protobuf versions."
        )
    onnx.checker.check_model(encoded)
    with out.open("xb") as stream:
        stream.write(encoded)
    return {"kind": kind, "size": len(encoded), "sha256": fingerprint}


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("src", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("kind", choices=["fp16", "int8"])
    print(json.dumps(convert(**vars(p.parse_args()))))
