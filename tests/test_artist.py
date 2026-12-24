"""Offline tests for the Danbooru projection using local synthetic images only."""

import csv
import json
import socket
import sys
from hashlib import sha256
from types import SimpleNamespace

import numpy as np
import pytest
from PIL import Image

from lse import __main__, artist, data, safebooru
from lse.kaloscope import MAPPING_SHA256, MODEL_SHA256, Kaloscope
from lse.visual import describe
from scripts.fixture import generate
from scripts.prepare import prepare


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    def blocked(*args):
        pytest.fail("artist tagging attempted network access")

    monkeypatch.setattr(socket, "getaddrinfo", blocked)
    monkeypatch.setattr(socket.socket, "connect", blocked)


@pytest.fixture
def index():
    return {
        "source": artist.SOURCE,
        "schema": artist.SCHEMA,
        "model_sha256": MODEL_SHA256,
        "mapping_sha256": MAPPING_SHA256,
        "checked_utc": "2026-12-24",
        "tags": {"kasuga_(kasuga39)": 1433142, "first": 10, "second": 11},
        "aliases": {"first_old": "first"},
    }


def test_registry_pins_model_site_and_one_step_aliases(tmp_path, index):
    path = tmp_path / "index.json"

    def read(obj, host=artist.HOST):
        path.write_text(json.dumps(obj))
        return safebooru.registry(path, host)

    assert read(index) == index
    for patch in (
        {"schema": "unknown"},
        {"model_sha256": MAPPING_SHA256},
        {"mapping_sha256": MODEL_SHA256},
        {"tags": {**index["tags"], "third": 10}},
        {"aliases": None},
        {"aliases": []},
        {"aliases": {"first": "second"}},
        {"aliases": {"rating:g": "first"}},
        {"aliases": {"x": "absent"}},
        {"aliases": {"x": "first_old", "first_old": "first"}},
        {"aliases": {"x": "y", "y": "x"}},
        {"aliases": {"x": ["first"]}},
    ):
        with pytest.raises(ValueError):
            read(index | patch)
    with pytest.raises(ValueError):
        read(index, safebooru.HOST)
    with pytest.raises(ValueError, match="unexpected Danbooru"):
        read(index | {"source": safebooru.HOST + "/tags"}, safebooru.HOST)


def test_project_normalizes_each_complete_view_before_averaging():
    # Separate logit offsets must not change each view's contribution.
    logits = np.log([[2.0, 5.0, 3.0], [8.0, 1.0, 1.0]]) + [[10000], [-10000]]
    np.testing.assert_allclose(artist.project(logits, 3), [0.5, 0.3, 0.2])
    for invalid in (logits[0], logits[:1], logits[:, :2], logits * np.inf):
        with pytest.raises(ValueError):
            artist.project(invalid, 3)


def test_pool_before_top_k_and_cutoff(index):
    head = artist.ArtistHead(index, ["first_old", "second", "first", "missing"])
    assert head.names == ["first", "second", "first", None]
    scores = np.array([0.2, 0.4, 0.3, 0.1])
    assert head.rank(scores, 1, 0.45) == (
        None,
        [{"tag": "first", "score": 0.5, "rank": 1, "class_id": 2, "class_ids": [0, 2]}],
    )
    assert head.rank(scores, 1, 0.51) == ("no_clear_match", [])
    assert head.rank(np.array([0.3, 0.4, 0.3, 0.0]), 1, 0)[1][0]["class_id"] == 0
    tie = np.array([0.2, 0.50000001, 0.29999999, 0])
    assert head.rank(tie, 5, 0) == ("no_clear_match", [])


def test_unknown_classes_neither_combined_nor_removed(index):
    head = artist.ArtistHead(index, ["x", "first", "second", "y"])
    reason, rows = head.rank(np.array([0.3, 0.4, 0.1, 0.2]), 5, 0)
    assert reason is None
    assert rows == [
        {"tag": "first", "class_id": 1, "rank": 1, "score": 0.4},
        {"tag": "second", "class_id": 2, "rank": 4, "score": 0.1},
    ]
    assert head.rank(np.array([0.4, 0.3, 0.1, 0.2]), 5, 0) == ("unverified_top_tag", [])
    for bad in ([1], [1, 2, 3, 4], [-1, 2, 0, 0], [1, np.nan, 0, 0]):
        with pytest.raises(ValueError):
            head.rank(np.array(bad), 5, 0)


def test_predict_views_preserves_center_and_white_pads_full_frame():
    model = Kaloscope.__new__(Kaloscope)
    views = []

    def run(outputs, inputs):
        assert outputs == ["out"]
        views.append(inputs["in"])
        return [np.array([[len(views), 0.0]])]

    model.input_name, model.output_name = "in", "out"
    model.session = SimpleNamespace(run=run)
    rgb = Image.new("RGB", (128, 64), "red")
    with pytest.raises(ValueError):
        model.predict_views(rgb.convert("L"))
    assert model.predict_views(rgb) is None
    rgb.paste("blue", (64, 0, 128, 64))
    np.testing.assert_array_equal(model.predict_views(rgb), [[1, 0], [2, 0]])
    center, full = views
    assert center.shape == full.shape == (1, 3, 448, 448)
    assert center[0, 2, 0, 0] < 0
    assert np.all(full[0, :, 0, :] > 2)
    assert full[0, 2, 224, 0] < 0 and full[0, 2, 224, -1] > 2


def test_cli_danbooru_and_print_hold(tmp_path, index, monkeypatch, capsys):
    path = tmp_path / "image.png"
    rgb = Image.new("RGB", (64, 64), "white")
    rgb.paste("navy", (10, 10, 40, 50))
    rgb.save(path)
    snapshot = tmp_path / "tags.json"
    snapshot.write_text(json.dumps(index))
    monkeypatch.setattr(sys, "argv", ["lse", "danbooru", str(snapshot), str(path)])
    assert __main__.main() == 0
    assert json.loads(capsys.readouterr().out)["reason"] == "model_required"
    model = SimpleNamespace(
        labels=("first_old", "second", "first"),
        predict_views=lambda _: np.log([[3, 4, 3], [2, 4, 4]]),
    )
    monkeypatch.setattr(safebooru, "Kaloscope", lambda _: model)
    monkeypatch.setattr(
        sys, "argv", sys.argv + ["--models", str(tmp_path), "--limit", "1"]
    )
    assert __main__.main() == 0
    result = json.loads(capsys.readouterr().out)
    assert result["views"] == 2 and result["score_type"] == artist.SCORE
    (candidate,) = result["candidates"]
    assert candidate["tag_id"] == 10 and candidate["class_ids"] == [0, 2]
    assert candidate["url"] == "https://danbooru.donmai.us/posts?tags=first+rating%3Ag"
    assert candidate["score"] == pytest.approx(0.6)
    vector = describe(rgb).vector
    index["print_guard"] = {
        "threshold": 0.99,
        "vectors": [vector / np.linalg.norm(vector)],
    }
    held = safebooru.analyze(path, index, tmp_path)
    assert held["reason"] == "print_reference" and held["candidates"] == []

    # Original evidence precedes model inference and keeps its Safebooru post link.
    original = safebooru.VERIFIED["posts"][0]
    post = dict(original, sha256=sha256(path.read_bytes()).hexdigest())
    monkeypatch.setitem(safebooru.VERIFIED, "posts", [post])
    monkeypatch.setattr(safebooru, "Kaloscope", lambda _: pytest.fail("ran model"))
    exact = safebooru.analyze(path, index, tmp_path)
    assert exact["status"] == "exact_post" and exact["score_type"] is None
    assert exact["candidates"][0]["post_url"] == original["url"]
    assert exact["candidates"][0]["url"].startswith(artist.HOST + "/posts?")


def test_guard_only_uses_reviewed_training_part_and_excludes_self(
    tmp_path, monkeypatch, index
):
    corpus = SimpleNamespace(
        id=sha256(b"test-manifest").hexdigest(),
        split_id=sha256(b"test-split").hexdigest(),
        root=tmp_path,
        parts={"train": [], "val": [{"file": "absent"}], "test": [{"file": "absent"}]},
    )
    with pytest.raises(ValueError, match="reviewed"):
        artist.fit_guard(corpus)
    monkeypatch.setattr(data, "CMA_MANIFESTS", {corpus.id})
    for name in ["navy", "red"]:
        im = Image.new("RGB", (64, 64), "white")
        im.paste(name, (12, 12, 40, 40))
        path = tmp_path / (name + ".png")
        im.save(path)
        corpus.parts["train"].append(
            {"file": path.name, "sha256": sha256(path.read_bytes()).hexdigest()}
        )
    guard = artist.fit_guard(corpus)
    first, second = np.asarray(guard["vectors"])
    assert guard["threshold"] == pytest.approx(first @ second)
    assert 0 < guard["threshold"] < 1
    assert artist.resembles_print(guard, first * 2)
    assert not artist.resembles_print(None, first)
    artist.validate(index | {"print_guard": guard}, safebooru.valid_name)
    for bad in (
        {"threshold": 0},
        {"threshold": True},
        {"split_sha256": "invalid"},
        {"threshold": np.inf},
        {"manifest_sha256": "unknown"},
        {"vectors": [[1.0], [1.0]]},
        {"vectors": [first]},
        {"vectors": [-first, second]},
        {"vectors": [first * 2, second]},
    ):
        with pytest.raises(ValueError):
            artist.validate(index | {"print_guard": guard | bad}, safebooru.valid_name)


def test_training_aliases_resolved_before_split_and_rights_still_required(
    tmp_path, index
):
    root = tmp_path / "images"
    generate(root, 5)
    manifest = root / "manifest.json"
    images = json.loads(manifest.read_bytes())["images"]
    manifest.rename(root / "synthetic.json")
    labels = sorted({r["label"] for r in images})
    index["tags"].update({label: i for i, label in enumerate(labels, 100)})
    index["aliases"]["former_name"] = images[0]["label"]
    snapshot = tmp_path / "tags.json"
    snapshot.write_text(json.dumps(index))
    ledger = root / "ledger.csv"

    def write(first_label, allowed="true"):
        with ledger.open("w", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=list(images[0]))
            writer.writeheader()
            writer.writerow(
                dict(images[0], label=first_label, training_allowed=allowed)
            )
            for r in images[1:]:
                writer.writerow(dict(r, training_allowed="true"))

    write("former_name", "false")
    with pytest.raises(ValueError, match="approval"):
        prepare(ledger, snapshot, danbooru=True)
    write("unverified")
    with pytest.raises(ValueError, match="verified Danbooru"):
        prepare(ledger, snapshot, danbooru=True)
    assert not manifest.exists()
    write("former_name")
    prepare(ledger, snapshot, danbooru=True)
    doc = json.loads(manifest.read_bytes())
    assert doc["artist_tags"]["source"] == artist.SOURCE
    assert doc["images"][0]["label"] == images[0]["label"]
    assert all(index["tags"][r["label"]] == r["tag_id"] for r in doc["images"])
