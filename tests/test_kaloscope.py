"""Small local contract tests. No third-party model or artwork required."""

import hashlib
from types import SimpleNamespace

import numpy as np
import pytest
from PIL import Image

from lse import kaloscope as k

HEADER = b"class_id,class_name\r\n"
CSV = HEADER + b"0,a_(b)\r\n1,+a\r\n2,'name\r\n"


def test_mapping_keeps_tag_characters():
    assert k._labels(CSV, 3) == ("a_(b)", "+a", "'name")


@pytest.mark.parametrize(
    "raw",
    [
        b"id,name\n0,a\n1,b\n",
        HEADER + b"0,a\n2,b\n",
        HEADER + b"0,a\n0,b\n",
        HEADER + b"0,a\n1,a\n",
        HEADER + b"0,a\n",
        HEADER + b"0,a\n1,\n",
        HEADER + b"0,a\n1,b c\n",
    ],
)
def test_bad_mapping(raw):
    with pytest.raises(ValueError):
        k._labels(raw, 2)


def test_bad_checksums_before_loading(tmp_path, monkeypatch):
    (tmp_path / "mapping.csv").write_bytes(CSV)
    with pytest.raises(ValueError, match="mapping.csv SHA-256"):
        k.Kaloscope(tmp_path)
    monkeypatch.setattr(k, "MAPPING_SHA256", hashlib.sha256(CSV).hexdigest())
    monkeypatch.setattr(k, "CLASSES", 3)
    (tmp_path / "kaloscope.onnx").write_bytes(b"truncated")
    with pytest.raises(ValueError, match="kaloscope.onnx SHA-256"):
        k.Kaloscope(tmp_path)


def test_io_shapes():
    inp = SimpleNamespace(
        name="image", shape=["batch", 3, 448, 448], type="tensor(float)"
    )
    out = SimpleNamespace(name="logits", shape=["batch", 39261], type="tensor(float)")
    session = SimpleNamespace(get_inputs=lambda: [inp], get_outputs=lambda: [out])
    assert k._check_io(session) == ("image", "logits")
    inp.shape = [1, 3, 224, 224]
    with pytest.raises(ValueError, match="shape"):
        k._check_io(session)
    inp.shape = [1, 3, 448, 448]
    out.shape = [1, 39260]
    with pytest.raises(ValueError, match="shape"):
        k._check_io(session)
    out.type = "tensor(float16)"
    with pytest.raises(ValueError, match="float32"):
        k._check_io(session)


def test_full_softmax_before_limit():
    labels = ("a", "b", "c")
    logits = np.array([[1000, 1001, 1000]], dtype=np.float32)
    expected = np.e / (2 + np.e)
    assert k._rank(logits, labels, 1, 0) == [
        {"class_id": 1, "tag": "b", "score": pytest.approx(expected)}
    ]
    assert not k._rank(logits, labels, 2, 0.6)
    assert not k._rank(np.array([[3, 3, 1]]), labels, 2, 0)
    for bad in (
        np.array([[1, np.inf, 3]]),
        np.array([[np.nan, 0, 1]]),
        np.zeros((2, 3)),
        np.zeros((1, 1)),
    ):
        with pytest.raises(ValueError, match="logits"):
            k._rank(bad, labels, 2, 0)


def test_center_and_normalization():
    im = Image.new("RGB", (650, 497), "red")
    im.paste("blue", (325, 0, 650, 497))
    result = k._preprocess(im)
    assert result.dtype == np.float32 and result.shape == (1, 3, 448, 448)
    assert result.flags.c_contiguous
    np.testing.assert_allclose(
        result[0, :, 0, 0],
        (np.array([1, 0, 0]) - [0.485, 0.456, 0.406]) / [0.229, 0.224, 0.225],
        rtol=1e-6,
    )
    assert result[0, 2, 0, -1] > 2
    assert k._preprocess(Image.new("RGB", (4096, 7))) is None
    # A detailed margin outside the center crop cannot make a blank crop usable.
    wide = Image.new("RGB", (50000, 8), "white")
    wide.paste("black", (0, 0, 10, 8))
    assert k._preprocess(wide) is None


def test_rank_low_information_and_validation(tmp_path):
    model = k.Kaloscope.__new__(k.Kaloscope)
    path = tmp_path / "image.png"
    Image.new("RGBA", (20, 20), (255, 0, 0, 0)).save(path)
    assert model.rank(path) == []
    for limit, score in [(26, 0), (1.5, 0), (0, 0), (1, -1), (1, 1.1), (1, np.nan)]:
        with pytest.raises(ValueError, match="limit"):
            model.rank(path, limit, score)


def test_toy_cpu_model_end_to_end(tmp_path, monkeypatch):
    # Each channel mean is a logit. No classifier weights are needed for this
    # exercise of the file reader, runtime, channel order and label mapping.
    from onnx import TensorProto, helper

    image = helper.make_tensor_value_info(
        "pixels", TensorProto.FLOAT, ["batch", 3, 448, 448]
    )
    output = helper.make_tensor_value_info(
        "prediction", TensorProto.FLOAT, ["batch", 3]
    )
    mean = helper.make_node(
        "ReduceMean", ["pixels"], ["prediction"], axes=[2, 3], keepdims=0
    )
    graph = helper.make_graph([mean], "channel_mean", [image], [output])
    raw = helper.make_model(
        graph, opset_imports=[helper.make_opsetid("", 17)], ir_version=9
    ).SerializeToString()
    monkeypatch.setattr(k, "MODEL_SHA256", hashlib.sha256(raw).hexdigest())
    monkeypatch.setattr(k, "MAPPING_SHA256", hashlib.sha256(CSV).hexdigest())
    monkeypatch.setattr(k, "CLASSES", 3)
    (tmp_path / "mapping.csv").write_bytes(CSV)
    (tmp_path / "kaloscope.onnx").write_bytes(raw)

    path = tmp_path / "color.png"
    color = Image.new("RGB", (40, 32), "blue")
    color.paste("green", (0, 0, 10, 32))
    color.save(path)
    model = k.Kaloscope(tmp_path)
    (top,) = model.rank(path, limit=1)
    assert top["tag"] == "'name" and top["class_id"] == 2
    assert 0.5 < top["score"] < 1
    assert model.rank(path, min_score=1) == []
