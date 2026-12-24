import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from lse import gallery
from lse.bundle import build
from lse.data import Corpus
from lse.export import export_gallery, session
from lse.visual import describe
from scripts.fixture import generate


@pytest.mark.parametrize(
    "color,temperature,hex_code",
    [
        ("red", "warm", "#ff0000"),
        ("blue", "cool", "#0000ff"),
        ("white", "neutral", "#ffffff"),
        ("black", "neutral", "#000000"),
    ],
)
def test_uniform(color, temperature, hex_code):
    f = describe(Image.new("RGB", (256, 156), color))
    assert f.report["temperature"] == temperature
    assert f.report["palette"] == [{"hex": hex_code, "share": 1}]
    assert f.report["low_information"]
    assert f.report["contrast"] == pytest.approx(0, abs=1e-12)
    assert not f.report["edge_density"]
    assert f.report["flat_area"] == 1
    assert np.isfinite(f.vector).all() and f.vector.shape == (300,)


def test_dark_ridges_and_balance():
    a = np.zeros((80, 60, 3), dtype=np.uint8)
    a[:40] = 255
    a[10] = 0
    f = describe(Image.fromarray(a))
    assert f.report["dark_ridges"] > 0
    assert f.report["light_balance"] == "top"
    assert sum(f.report["histogram"]) == pytest.approx(1)
    assert sum(t["share"] for t in f.report["palette"]) == pytest.approx(1)
    assert f.report["contrast"] > 0.49
    assert f.report["saturation"] == 0


@pytest.fixture(scope="module")
def trained(tmp_path_factory):
    root = tmp_path_factory.mktemp("small") / "assets"
    generate(root, 9)
    c = Corpus(root / "manifest.json")
    g = gallery.fit(c)
    f = root / "fixture.gallery.json"
    gallery.save(g, f)
    return c, gallery.load_gallery(f), f


def test_no_test_fit(trained, monkeypatch):
    c, g, _ = trained
    assert {r["id"] for r in g["works"]} == {r["sha256"] for r in c.parts["train"]}
    monkeypatch.setitem(c.parts, "test", [])
    np.testing.assert_allclose(gallery.fit(c)["head"], g["head"])


def test_match_sort_self_blank(trained, tmp_path):
    c, g, _ = trained
    row = c.parts["train"][0]
    img = c.root / row["file"]
    result = gallery.match(g, img, 3, img)
    assert result["style_cosine"] == pytest.approx(1)
    found = result["similar_works"]
    assert len(found) == 3 and all(x["id"] != row["sha256"] for x in found)
    assert [x["cosine"] for x in found] == sorted(
        [x["cosine"] for x in found], reverse=True
    )
    assert len(result["similar_artists"]) == 3
    assert "probability" not in result
    white = tmp_path / "white.png"
    Image.new("RGB", (10, 10), "white").save(white)
    result = gallery.match(g, white, compare=img)
    assert result["status"] == "unknown" and not result["candidates"]
    assert result["reason"] == "low_information" and result["style_cosine"] is None
    assert not result["similar_artists"] and not result["similar_works"]
    with pytest.raises(ValueError):
        gallery.match(g, img, 0)


def test_group_exclusion():
    g = {
        "vectors": [[1, 0], [0.95, 0.1], [0.9, 0.1], [0.8, 0.1], [0.7, 0.1]],
        "works": [
            {"group": k, "id": str(i), "label": k, "accession": None}
            for i, k in enumerate("aabbc")
        ],
    }
    assert [r["id"] for r in gallery.neighbors(g, np.array([1, 0]), "0", 5)] == [
        "2",
        "4",
    ]


def test_rejection_keeps_retrieval(trained):
    c, g, _ = trained
    result = gallery.match(dict(g, threshold=99), c.root / c.parts["val"][0]["file"])
    assert result["status"] == "unknown" and result["candidates"] == []
    assert result["similar_works"] and result["similar_artists"]
    assert gallery.decide(np.array([0.2, 0.2]), 0.9, 0, False) == "ambiguous"


def test_disjoint_and_evaluate(trained):
    c, g, _ = trained
    with pytest.raises(ValueError, match="mismatch"):
        gallery.evaluate(dict(g, split_sha256="other"), c)
    with pytest.raises(ValueError, match="held-out"):
        gallery.evaluate(g, c, "train")
    result = gallery.evaluate(g, c)
    assert result["known"] == len([r for r in c.parts["test"] if r["role"] == "known"])
    assert 0 <= result["retrieval_hit_at_1"] <= result["retrieval_hit_at_5"] <= 1
    assert result["top5"] >= result["top1"]


def test_bad_gallery(tmp_path, trained):
    _, g, _ = trained
    path = tmp_path / "bad.json"
    for update in (
        {"schema": "old"},
        {"head": []},
        {"threshold": float("nan")},
        {"scale": [0.0] * 300},
    ):
        path.write_text(json.dumps(dict(g, **update)))
        with pytest.raises(ValueError):
            gallery.load_gallery(path)


def test_onnx_projection(tmp_path, trained):
    c, g, _ = trained
    path = tmp_path / "projection.onnx"
    export_gallery(g, path)
    raw, _, _ = gallery.samples(c, "test")
    z = gallery.encode(g, raw)
    results = session(path).run(None, {"features": raw.astype(np.float32)})
    for actual, expected in zip(
        results,
        [z] + [z @ np.array(g[k]).T for k in ("head", "centers", "vectors")],
        strict=True,
    ):
        np.testing.assert_allclose(actual, expected, atol=1e-5)


def test_html_escaping_and_opt_in(trained, tmp_path):
    corpus, g, _ = trained
    html = tmp_path / "test.html"
    original = corpus.parts["train"][0]
    g = dict(g, version="</script><script>alert('x')</script>")
    report = build(corpus, g, html, [])
    page = html.read_text()
    assert not report["examples"] and not report["thumbnails"]
    assert (
        "</script><script>alert(" not in page and "data:image/jpeg;base64" not in page
    )
    assert "default-src 'none'" in page and "<!--PAYLOAD-->" not in page
    assert original["file"] not in page and str(corpus.root) not in page
    with pytest.raises(FileExistsError):
        build(corpus, g, html, [])


def test_cli(trained):
    corpus, _g, path = trained
    image = str(corpus.root / corpus.parts["val"][0]["file"])

    def run(*args):
        return subprocess.run(
            [sys.executable, "-m", "lse", *args], capture_output=True, check=False
        )

    assert "visual" in json.loads(run("describe", image).stdout)
    assert "similar_works" in json.loads(run("match", path, image).stdout)
    failure = run("match", Path("missing.json"), image)
    assert (
        failure.returncode == 2
        and not failure.stdout
        and "error" in json.loads(failure.stderr)
    )
