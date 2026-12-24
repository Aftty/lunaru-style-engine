import hashlib
from types import SimpleNamespace

import numpy as np
import pytest
from PIL import Image

from scripts import wd_tags as wd


def test_padding_bgr_and_limits():
    rgb = Image.new("RGB", (448, 224), (10, 20, 30))
    x = wd.pixels(rgb)
    assert (
        x.shape == (1, 448, 448, 3) and x.dtype == np.float32 and x.flags.c_contiguous
    )
    assert list(x[0, 0, 0]) == [255] * 3 and list(x[0, 112, 0]) == [30, 20, 10]
    for invalid in [Image.new("RGB", (640, 8)), Image.new("RGBA", (80, 80))]:
        with pytest.raises(ValueError):
            wd.pixels(invalid)


def test_selection_filters_categories_vocabulary_scores_and_orders():
    labels = [
        ("0", "flower"),
        ("4", "pikachu"),
        ("0", "rain"),
        ("0", "unreviewed"),
        ("9", "flower"),
        ("4", "flower"),
    ]
    x = np.array([[0.4, 0.82, 0.7, 0.999, 1.0, 0.98]])
    selected = wd.select(x, labels, limit=1)
    assert selected == {"general": [{"tag": "rain", "score": 0.7}], "character": []}
    assert wd.select(x, labels, character=0.8)["character"] == [
        {"tag": "pikachu", "score": 0.82}
    ]
    for bad in (x[0], x + 1, x * np.nan):
        with pytest.raises(ValueError):
            wd.select(bad, labels)
    with pytest.raises(ValueError):
        wd.select(x, labels, limit=0)


def test_pins_checked_before_inference_and_offline_by_default(tmp_path, monkeypatch):
    monkeypatch.setattr(
        wd, "urlopen", lambda *a, **kw: pytest.fail("attempted network access")
    )
    monkeypatch.setattr(
        wd, "FILES", {"model.onnx": (2, hashlib.sha256(b"OK").hexdigest())}
    )
    with pytest.raises(ValueError, match="missing"):
        wd.Tagger(tmp_path)
    (tmp_path / "model.onnx").write_bytes(b"XX")
    with pytest.raises(ValueError, match="SHA-256"):
        wd.Tagger(tmp_path, fetch=True)
    assert (tmp_path / "model.onnx").read_bytes() == b"XX"


def test_blank_file_has_no_suggestions(tmp_path):
    blank = tmp_path / "blank.png"
    Image.new("RGB", (100, 50), "black").save(blank)
    tagger = wd.Tagger.__new__(wd.Tagger)
    tagger.session = SimpleNamespace(run=lambda *_: pytest.fail("blank ran model"))
    assert tagger.tags(blank) == {
        "general": [],
        "character": [],
        "reason": "low_information",
    }
