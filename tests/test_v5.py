"""V5 contract tests. No artwork or external network access is required."""

from hashlib import sha256
from types import SimpleNamespace

import numpy as np
import pytest
from PIL import Image

from lse import artist, v5
from scripts import eval_v5


@pytest.fixture
def head():
    index = {
        "source": artist.SOURCE,
        "checked_utc": "2026-12-24",
        "tags": {"a": 31, "b": 32, "+c": 33},
        "aliases": {"old_a": "a"},
    }
    return artist.ArtistHead(index, ["a", "b", "old_a", "+c", "u", "v"])


def test_projection_all_slots(tmp_path, monkeypatch):
    # Same dimensions and pooling cardinality as the release. The release
    # benchmark also executes this projection audit against the real files.
    path = tmp_path / "tags.json"
    path.write_bytes(b"synthetic")
    monkeypatch.setattr(v5, "SNAPSHOT_SHA256", sha256(path.read_bytes()).hexdigest())
    labels = [f"artist_{n}" for n in range(39261)]
    index = {
        "tags": {name: i + 1 for i, name in enumerate(labels[:39027])},
        "aliases": {labels[39027 + i]: labels[i] for i in range(34)},
    }
    monkeypatch.setattr(v5, "registry", lambda *args: index)
    head, counts = v5.projection(path, labels)
    assert counts["artist_tags"] == 39027
    assert counts["mapped_outputs"] == 39061
    assert len(set(head.dest[:39061])) == 39027
    assert len(set(head.dest)) == 39027 + 200
    for slot in [0, 39026, 39060, 39061, 39260]:
        logits = np.zeros((1, len(labels)))
        logits[0, slot] = 50
        reason, candidates, _ = v5.rank_views(head, logits, limit=1)
        if slot < 39061:
            assert not reason and candidates[0]["tag"] == head.names[slot]
        else:
            assert reason == "unverified_top_tag" and not candidates
    del index["tags"][labels[500]]
    with pytest.raises(ValueError, match="coverage"):
        v5.projection(path, labels)
    path.write_bytes(b"changed")
    with pytest.raises(ValueError, match="snapshot"):
        v5.projection(path, labels)


def test_pooling_before_top_k_and_threshold(head):
    probs = np.array([[0.18, 0.3, 0.2, 0.01, 0.16, 0.15]])
    reason, rows, per_view = v5.rank_views(head, np.log(probs), limit=1)
    assert not reason and not per_view
    assert len(rows) == 1
    assert rows[0]["score"] == pytest.approx(0.38)
    assert rows[0]["tag_id"] == 31 and rows[0]["class_id"] == 2
    assert rows[0]["class_ids"] == [0, 2]
    assert v5.rank_views(head, np.log(probs), min_score=0.39)[0] == "no_clear_match"


def test_disagreement_and_averaging(head):
    logits = np.array([[99, 92, 93, 91, 91, 89], [0, 0, 0, 1, 0, 0]])
    reason, rows, views = v5.rank_views(head, logits, "balanced")
    assert not reason and rows[0]["tag"] == "a"
    expected = head.pool(artist.project(logits, 6))
    assert rows[0]["score"] == pytest.approx(expected[0])
    assert views["center"]["tag"] == "a" and views["full"]["tag"] == "+c"
    assert "%2Bc+rating%3Ag" in views["full"]["url"]
    assert v5.rank_views(head, logits, "strict") == ("view_disagreement", [], {})
    assert v5.rank_views(head, logits[[0, 0]], "strict")[0] is None
    assert v5.rank_views(head, np.zeros((1, 6)), "fast", min_score=1)[1] == []


def test_ties_and_unverified_winner(head):
    for row, reason in [
        ([0, 10, 0, 10, 0, 0], "no_clear_match"),
        ([0, 0, 0, 0, 8, 7], "unverified_top_tag"),
    ]:
        assert v5.rank_views(head, np.array([row])) == (reason, [], {})


@pytest.mark.parametrize(
    "mode,limit,threshold,values",
    [
        ("fast", 1, 0, np.zeros((2, 6))),
        ("strict", 1, 0, np.zeros((1, 6))),
        ("fast", 1, 0, np.full((1, 6), np.nan)),
        ("other", 1, 0, np.zeros((1, 6))),
        ("fast", 26, 0, np.zeros((1, 6))),
        ("fast", 5, 1.1, np.zeros((1, 6))),
    ],
)
def test_invalid_rank_request(head, mode, limit, threshold, values):
    with pytest.raises(ValueError):
        v5.rank_views(head, values, mode, limit, threshold)


def test_fast_single_call_and_rejection(tmp_path, head):
    model = v5.Vision5.__new__(v5.Vision5)
    calls = []

    def run(outputs, inputs):
        calls.append(inputs["input"].shape)
        return [np.array([[0, 8, 0, 0, 1, 0]])]

    model.net = SimpleNamespace(
        sha256="test",
        storage="test",
        session=SimpleNamespace(run=run),
        input_name="input",
        output_name="output",
    )
    model.head = head
    model.coverage = {}
    path = tmp_path / "art.png"
    im = Image.new("RGB", (30, 30), "white")
    im.save(path)
    assert model.analyze(path)["reason"] == "low_information"
    assert not calls
    im.paste("red", (0, 0, 15, 30))
    im.save(path)
    result = model.analyze(path)
    assert calls == [(1, 3, 448, 448)]
    assert result["views"] == 1 and result["candidates"][0]["tag"] == "b"
    assert not result["weak"]
    labels = [f"t_{n}" for n in range(100)]
    model.head = artist.ArtistHead(
        {**head.index, "tags": {name: n + 1 for n, name in enumerate(labels)}}, labels
    )
    model.net.session.run = lambda *args: [np.arange(100)[None] / 100]
    result = model.analyze(path, limit=25)
    assert result["weak"] and len(result["candidates"]) == 25
    path.write_bytes(b"not an image")
    with pytest.raises(ValueError, match="invalid image"):
        model.analyze(path)


def test_eval_does_not_credit_controls():
    examples = [
        {"truth": "x", "fast": ["z", "x"], "fast_peak": 0.1},
        {"truth": "x", "fast": ["x"], "fast_peak": 0.02},
        {"truth": "y", "fast": [], "fast_peak": None},
    ]
    counts = eval_v5.summarize(examples, "fast", False)
    assert counts == {
        "n": 3,
        "ranked": 2,
        "top1": 1,
        "top5": 2,
        "at_005": 1,
        "correct_at_005": 0,
    }
    assert eval_v5.summarize(examples, "fast", True) == {
        "n": 3,
        "ranked": 2,
        "at_005": 1,
    }
