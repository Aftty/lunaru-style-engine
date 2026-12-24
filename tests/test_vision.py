"""End-to-end Vision smoke tests with original geometric patterns, no external data."""

import json

import numpy as np
import pytest
import torch
from PIL import Image

from lse.data import Corpus
from lse.images import read_image
from lse.vision import Vision, grid, register, retrieve, supported, tags, validate
from lse.vision_train import evaluate, fit
from scripts.fixture import generate


@pytest.fixture(scope="module")
def trained(tmp_path_factory):
    root = tmp_path_factory.mktemp("vision")
    generate(root / "patterns", 6)
    corpus = Corpus(root / "patterns" / "manifest.json")
    out = root / "run"
    threads = torch.get_num_threads()
    try:
        with torch.random.fork_rng(devices=[]):
            fit(corpus, out, epochs=1)
    finally:
        torch.set_num_threads(threads)
    return corpus, out, Vision(out / "vision.json")


def test_export_and_split(trained):
    corpus, out, vision = trained
    doc = vision.info
    report = json.loads((out / "report.json").read_bytes())
    assert doc["domain"] == "synthetic"
    assert doc["manifest"] == corpus.id and doc["split"] == corpus.split_id
    assert {w["id"] for w in doc["works"]} == {
        row["sha256"] for row in corpus.parts["train"]
    }
    assert validate(doc) == (out / "vision.onnx").read_bytes()
    assert report["sha256"] == doc["sha256"]
    assert report["epochs"] == report["best_epoch"] == 1
    assert max(report["max_errors"]) <= 1e-4
    assert report["threshold"] == doc["threshold"]
    test = report["test"]
    assert test["known"] + test["unknown"] == len(corpus.parts["test"])
    assert (
        0 <= test["accepted_correct"] <= test["top1"] <= test["top5"] <= test["known"]
    )
    assert 0 <= test["unknown_accepted"] <= test["unknown"]
    with pytest.raises(FileExistsError):
        fit(corpus, out, epochs=1)
    with pytest.raises(ValueError, match="positive epochs"):
        fit(corpus, out, epochs=0)


def test_rank_and_reject(trained, monkeypatch):
    corpus, _, vision = trained
    row = corpus.parts["train"][0]
    image = corpus.root / row["file"]
    monkeypatch.setitem(vision.info, "threshold", -100.0)
    result = vision.analyze(image)
    json.dumps(result, allow_nan=False)
    assert result["status"] == "ranked"
    assert result["score_type"] == "ranking_only"
    assert set(result["regions"]) == {"top", "middle", "bottom", "center"}
    scores = [r["score"] for r in result["candidates"]]
    assert len(scores) == 5 and scores == sorted(scores, reverse=True)
    assert all(r["id"] != row["sha256"] for r in result["related"])
    sims = [r["similarity"] for r in result["related"]]
    assert len(sims) == 5 and sims == sorted(sims, reverse=True)
    monkeypatch.setitem(vision.info, "threshold", 100.0)
    rejected = vision.analyze(image)
    assert rejected["status"] == "unknown" and not rejected["candidates"]
    assert rejected["reason"] == "outside_reference"


def test_evaluation_ties_and_unregistered():
    # Include a correct hit, a tie, a negative winner and an accepted stranger.
    scores = np.array([[1, 0], [1, 1], [-2, -1], [0.1, 0.9]])
    assert evaluate(scores, np.ones((4, 2)), np.array([0, 1, -1, -1]), 0) == {
        "known": 2,
        "unknown": 2,
        "top1": 1,
        "top5": 2,
        "accepted_correct": 1,
        "known_held": 1,
        "unknown_accepted": 1,
    }


def test_grid_and_tags():
    with pytest.raises(ValueError, match="too small"):
        grid(Image.new("RGB", (7, 31)))
    # Each 4x4 subpixel cell contains eight white and eight black pixels.
    rgb = np.zeros((256, 256, 3), dtype=np.uint8)
    rgb[::2] = 255
    result = grid(Image.fromarray(rgb))
    assert result.shape == (64, 64, 3) and (result == 128).all()
    assert tags(
        {
            "low_information": False,
            "saturation": 0,
            "luma": 0.8,
            "contrast": 0.28,
            "flat_area": 0.2,
            "dark_ridges": 0.01,
            "warmth": 0,
        }
    ) == [
        "monochrome",
        "high_key",
        "high_contrast",
    ]


def test_bad_image_and_low_information(trained, tmp_path):
    _, _, vision = trained
    path = tmp_path / "test.png"
    path.write_bytes(b"not an image")
    with pytest.raises(ValueError, match="invalid image"):
        vision.analyze(path)
    white = Image.new("RGB", (64, 64), "white")
    white.save(path)
    result = vision.analyze(path)
    assert result["status"] == "unknown" and result["reason"] == "low_information"
    assert not result["candidates"] and not result["tags"] and not result["related"]
    with pytest.raises(ValueError, match="low information"):
        vision.infer(white)


@pytest.mark.parametrize(
    "change",
    [
        {"schema": "old"},
        {"labels": []},
        {"labels": ["one"]},
        {"threshold": float("nan")},
        {"dimensions": 10},
        {"works": []},
        {"onnx": "!!!"},
        {"sha256": "0" * 64},
    ],
)
def test_reject_invalid_bundle(trained, tmp_path, change):
    path = tmp_path / "bad.json"
    path.write_text(json.dumps({**trained[2].info, **change}))
    with pytest.raises(ValueError):
        Vision(path)


def test_profiles(trained, tmp_path):
    corpus, _, vision = trained
    profile = tmp_path / "profiles.json"
    assert register(vision, corpus, profile) == {"registered": len(corpus.labels)}
    doc = json.loads(profile.read_bytes())
    assert doc["manifest"] == corpus.id and doc["split"] == corpus.split_id
    assert set(doc["profiles"]) == set(corpus.labels)
    label = corpus.labels[0]
    vectors = [
        vision.infer(read_image(corpus.root / row["file"])[0])[0]
        for row in corpus.parts["train"]
        if row["label"] == label
    ]
    mean = np.mean(vectors, axis=0)
    np.testing.assert_allclose(
        doc["profiles"][label], mean / np.linalg.norm(mean), atol=1e-6
    )
    image = corpus.root / corpus.parts["test"][0]["file"]
    result = retrieve(vision, profile, image)
    assert set(result) == {"similar_only"}
    scores = [r["cosine"] for r in result["similar_only"]]
    assert len(scores) == 5 and scores == sorted(scores, reverse=True)
    assert all(abs(s) <= 1.00001 for s in scores)
    with pytest.raises(FileExistsError):
        register(vision, corpus, profile)
    profile.write_text(json.dumps({**doc, "sha256": "0" * 64}))
    with pytest.raises(ValueError, match="another model"):
        retrieve(vision, profile, image)


@pytest.mark.parametrize("first", [float("nan"), 2.0])
def test_reject_invalid_profile(trained, tmp_path, first):
    corpus, _, vision = trained
    profile = tmp_path / "invalid.json"
    center = [first] + [0.0] * (vision.info["dimensions"] - 1)
    doc = {
        "sha256": vision.info["sha256"],
        "manifest": corpus.id,
        "split": corpus.split_id,
        "profiles": {"pattern": center},
    }
    profile.write_text(json.dumps(doc))
    image = corpus.root / corpus.parts["test"][0]["file"]
    with pytest.raises(ValueError):
        retrieve(vision, profile, image)


def test_neighbor_support():
    assert supported("a", ["a", "b", "a", "b", "a"])
    assert not supported("a", ["b", "a", "a", "a", "a"])
    assert not supported("a", ["a", "b", "a", "b", "b"])
    assert not supported("a", ["a", "b"])
    assert not supported("a", [])


def test_negative_reference(trained, tmp_path):
    import base64
    import hashlib

    from scripts.guard import check_disjoint

    corpus, _, model = trained
    with pytest.raises(ValueError, match="overlap"):
        check_disjoint(corpus, corpus)
    sample = corpus.root / corpus.parts["train"][0]["file"]
    raw = model.infer(read_image(sample)[0])[0].astype("<f4").tobytes()
    path = tmp_path / "controls.json"
    ctl = {
        "vectors": base64.b64encode(raw).decode(),
        "sha256": hashlib.sha256(raw).hexdigest(),
        "count": 1,
    }
    path.write_text(json.dumps({**model.info, "controls": ctl}))
    result = Vision(path).analyze(sample)
    assert result["status"] == "unknown" and not result["candidates"]
    assert abs(result["nearest_control"] - 1) < 1e-5
    ctl["sha256"] = "0" * 64
    path.write_text(json.dumps({**model.info, "controls": ctl}))
    with pytest.raises(ValueError, match="negative controls"):
        Vision(path)
