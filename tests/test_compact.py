"""Offline conversion tests using tiny synthetic data only."""

from hashlib import sha256

import numpy as np
import onnx
import onnxruntime as ort
import pytest
from onnx import TensorProto as T
from onnx import helper as h
from onnx import numpy_helper as nh

from lse import kaloscope
from scripts import compact
from scripts.check_dan import compare


def toy():
    w = np.linspace(-1, 1, 32 * 32, dtype=np.float32).reshape(32, 32)
    w[0, :] = 0  # A zero output row must still have a valid INT8 scale.
    b = np.linspace(0, 1, 32, dtype=np.float32)
    graph = h.make_graph(
        [h.make_node("Gemm", ["input", "weight", "bias"], ["output"], transB=1)],
        "toy",
        [h.make_tensor_value_info("input", T.FLOAT, [1, 32])],
        [h.make_tensor_value_info("output", T.FLOAT, [1, 32])],
        [nh.from_array(w, "weight"), nh.from_array(b, "bias")],
    )
    return (
        h.make_model(graph, ir_version=9, opset_imports=[h.make_opsetid("", 17)]),
        w,
        b,
    )


def test_compact_pins_match_runtime():
    expected = dict(fp32=compact.MODEL_SHA256, **compact.EXPECTED)
    assert {k: v["sha256"] for k, v in kaloscope.MODEL_FILES.items()} == expected
    assert all(v["size"] > 0 for v in kaloscope.MODEL_FILES.values())


@pytest.mark.parametrize(
    ("kind", "op", "tol"),
    [("fp16", "Cast", 0.0003), ("int8", "DequantizeLinear", 0.004)],
)
def test_compression_preserves_float_interface(kind, op, tol):
    m, w, b = toy()
    packed = compact.pack(m, kind)
    assert packed.graph.node[0].op_type == op
    assert packed.graph.initializer[1].data_type == T.FLOAT
    onnx.checker.check_model(packed)
    session = ort.InferenceSession(
        packed.SerializeToString(), providers=["CPUExecutionProvider"]
    )
    for row in (0, 18, 31):
        x = np.eye(32, dtype=np.float32)[row : row + 1]
        y = session.run(None, {"input": x})[0]
        np.testing.assert_allclose(y, x @ w.T + b, atol=tol)
        assert y.dtype == np.float32


def test_convert_rejects_unpinned_files_and_never_clobbers(tmp_path, monkeypatch):
    src = tmp_path / "source.onnx"
    out = tmp_path / "converted.onnx"
    original = toy()[0].SerializeToString()
    src.write_bytes(original)
    with pytest.raises(ValueError, match="original"):
        compact.convert(src, out, "int8")
    monkeypatch.setattr(compact, "MODEL_SHA256", sha256(original).hexdigest())
    with pytest.raises(ValueError, match="SHA-256"):
        compact.convert(src, out, "int8")
    assert not out.exists()
    expected = compact.pack(toy()[0], "int8").SerializeToString()
    monkeypatch.setitem(compact.EXPECTED, "int8", sha256(expected).hexdigest())
    result = compact.convert(src, out, "int8")
    assert result["size"] == len(expected) and out.read_bytes() == expected
    with pytest.raises(FileExistsError):
        compact.convert(src, out, "int8")
    assert src.read_bytes() == original and out.read_bytes() == expected


def test_comparison_must_match_input_manifest():
    outputs = [{"ids": [3, 2], "shown": 3, "peak": 0.8}]
    baseline = {
        "model_sha256": kaloscope.MODEL_SHA256,
        "cohort_sha256": "same",
        "predictions": [{"ids": [2, 3], "shown": None, "peak": 0.75}],
    }
    with pytest.raises(ValueError, match="cohort"):
        compare(outputs, baseline, "changed")
    diff = compare(outputs, baseline, "same")
    assert diff["changed_top1"] == diff["changed_display"] == 1
    assert diff["changed_top5_set"] == 0
    assert diff["max_peak_change"] == pytest.approx(0.05)
