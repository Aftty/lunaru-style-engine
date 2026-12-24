"""Offline tests. Simulated tag/post records below exist only in temporary fixtures."""

import json
from collections import Counter
from hashlib import sha256

import numpy as np
import pytest
import torch
from PIL import Image

from lse.data import require_rights
from lse.safevision import (
    HOST,
    Illustrations,
    SafeVision,
    decisions,
    fingerprint,
    label_map,
    verified_post,
)
from lse.safevision_train import fit
from lse.vision import Vision
from scripts.fixture import generate
from scripts.v4_folds import buckets
from scripts.v4data import rows


def test_v4_ledger():
    raw, records = rows()
    meta = json.loads(raw)
    ids = label_map(meta["artists"])
    assert ids == {"kasuga_(kasuga39)": 1433142, "tyson_tan": 1201194}
    assert len(records) == 68 and all(r["kind"] == "illustration" for r in records)
    assert all("clevelandart" not in r["source"] for r in records)
    known = [r for r in records if r["role"] == "known"]
    assert all(
        verified_post(r) and r["distribute_model"] and ids[r["label"]] == r["tag_id"]
        for r in known
    )
    assert Counter(r["safebooru"]["match_type"] for r in known) == {
        "file_md5": 12,
        "composition_only": 13,
    }
    assert all(r["training_allowed"] == (r["role"] == "known") for r in records)
    assert len({r["safebooru"]["post_id"] for r in known}) == 25


@pytest.mark.parametrize(
    "key,value",
    [
        ("status", "deleted"),
        ("rating", "s"),
        ("match_type", "guess"),
        ("tag", "tyson_tan"),
        ("tag_id", 0),
        ("image_sha256", "0" * 64),
        ("source", "https://example.org"),
    ],
)
def test_reject_unverified_post(key, value):
    row = rows()[1][0]
    row["safebooru"][key] = value
    assert not verified_post(row)


def test_no_promotion():
    example = next(r for r in rows()[1] if r["role"] == "unknown_test")
    require_rights(example, evaluation=True)
    with pytest.raises(ValueError):
        require_rights(example)
    with pytest.raises(ValueError):
        require_rights({**example, "role": "known"}, evaluation=True)


def test_class_specific_rejection():
    scores = np.array([[1.0, 0.0], [0.0, 1.0], [0.5, 0.5], [1.0, 0.0], [-1.0, -2.0]])
    near = np.array([[0.7, 0.5], [0.5, 0.7], [0.2, 0.1], [0.6, 0.9], [0.9, 0.8]])
    _, _, mask = decisions(scores, near, np.array([0, 1]), [1.1, 1.3])
    assert mask.tolist() == [True, False, False, False, False]


@pytest.fixture(scope="module")
def fixture(tmp_path_factory):
    root = tmp_path_factory.mktemp("v4")
    generate(root / "synthetic", 6)
    path = root / "synthetic/manifest.json"
    doc = json.loads(path.read_text())
    doc.update(domain="artist", source=HOST + "/tags", artists=[])
    names = {}
    for k, r in enumerate(doc["images"]):
        name = r["label"]
        r.update(
            kind="illustration",
            source="https://example.invalid/test",
            title=r["file"],
            author=name,
            license_url="https://creativecommons.org/publicdomain/zero/1.0/",
            license="CC0-1.0",
        )
        if r["role"] == "known":
            ident = names.setdefault(name, len(names) + 1)
            r.update(
                tag_id=ident,
                distribute_model=True,
                use="fit",
                safebooru={
                    "source": HOST + "/posts/" + str(k + 1),
                    "status": "active",
                    "rating": "g",
                    "post_id": k + 1,
                    "tag_id": ident,
                    "tag": name,
                    "image_sha256": r["sha256"],
                    "sha256": "0" * 64,
                    "match_type": "composition_only",
                },
            )
        else:
            r.update(training_allowed=False, evaluation_allowed=True, use=r["role"])
    for name, ident in names.items():
        doc["artists"].append(
            {
                "tag": name,
                "tag_id": ident,
                "source": HOST + "/tags?search[category]=1&search[name]=" + name,
                "sha256": "0" * 64,
                "category": 1,
            }
        )
    path.write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n")
    corpus = Illustrations(path)
    out = root / "fit"
    original = torch.get_num_threads()
    try:
        with torch.random.fork_rng(devices=[]):
            fit(corpus, out, epochs=1)
    finally:
        torch.set_num_threads(original)
    return corpus, out


def test_training_graph(fixture):
    corpus, out = fixture
    net = SafeVision(out / "vision4.json")
    assert net.info["dimensions"] == 553
    assert len(net.info["thresholds"]) == len(corpus.labels)
    assert net.info["sha256"] == sha256((out / "vision4.onnx").read_bytes()).hexdigest()
    assert {w["id"] for w in net.info["works"]} == {
        r["sha256"] for r in corpus.parts["train"]
    }
    train = corpus.parts["train"][0]
    r = net.analyze(corpus.root / train["file"])
    assert r["training_file"]
    assert all(t["id"] != train["sha256"] for t in r["related"])
    assert all(t["tag_id"] == corpus.ids[t["tag"]] for t in r["candidates"])
    r = net.analyze_rgb(Image.new("RGB", (128, 128), "white"), "")
    assert r["reason"] == "low_information" and not r["candidates"]
    with pytest.raises(ValueError):
        Vision(out / "vision4.json")
    folds, val = buckets(corpus)
    assert {r["role"] for r in val} == {"unknown_val"}
    assert len({r["sha256"] for fold in folds for r in fold}) == 36


@pytest.mark.parametrize("variant", ["threshold", "legacy", "mapping", "graph"])
def test_metadata_integrity(fixture, tmp_path, variant):
    _, out = fixture
    info = json.loads((out / "vision4.json").read_bytes())
    if variant == "threshold":
        info["thresholds"][0] = -1.0
        info["fingerprint"] = fingerprint(info)
    elif variant == "legacy":
        info["controls"] = {}
    elif variant == "mapping":
        info["artists"][0]["tag_id"] = 100
    else:
        info["sha256"] = "f" * 64
    p = tmp_path / "edited.json"
    p.write_text(json.dumps(info))
    with pytest.raises(ValueError):
        SafeVision(p)
