import json
from hashlib import sha256

import numpy as np
import onnxruntime as ort
import pytest

from lse import artist
from lse.kaloscope import MAPPING_SHA256, MODEL_SHA256
from lse.safebooru import VERIFIED
from scripts.dan_tags import collect, page
from scripts.export_artist import graph

PIN = {
    "name": VERIFIED["tag"],
    "category": 1,
    "is_deprecated": False,
    "post_count": 298,
    "id": VERIFIED["tag_id"],
}
LINK = {
    "status": "active",
    "antecedent_name": "old",
    "consequent_name": VERIFIED["tag"],
}


def test_api_projection_is_artist_only_and_deprecation_aware():
    rows = [PIN] + [
        PIN | {"id": i, "name": f"tag_{i}"} | patch
        for i, patch in enumerate(
            [
                {"category": 0},
                {"is_deprecated": True},
                {"post_count": 0},
                {"category": True},
                {"name": "a:b"},
            ],
            1,
        )
    ]
    links = [
        LINK,
        LINK,
        LINK | {"status": "deleted", "antecedent_name": "bad"},
        LINK | {"antecedent_name": "orphan", "consequent_name": "absent"},
    ]
    tags, aliases = collect([("aliases", links), ("tags", rows)])
    assert tags == {VERIFIED["tag"]: 1433142}
    assert aliases == {"old": VERIFIED["tag"]}
    for extra in (
        [PIN | {"id": 88}],
        [PIN | {"name": "second"}],
        [PIN | {"name": "old", "id": 30}],
    ):
        with pytest.raises(ValueError):
            collect([("tags", [PIN, *extra]), ("aliases", links)])
    with pytest.raises(ValueError):
        collect(
            [("tags", [PIN]), ("aliases", [LINK, LINK | {"consequent_name": "other"}])]
        )


def test_changed_or_unexpected_sources_are_rejected(tmp_path):
    raw = json.dumps([PIN]).encode()
    file = tmp_path / "tags-1.json"
    file.write_bytes(raw)
    record = {
        "sha256": sha256(raw).hexdigest(),
        "url": "https://danbooru.donmai.us/posts.json",
    }
    assert page(tmp_path, file.name, record, False) == [PIN]
    file.write_bytes(b"[]")
    with pytest.raises(ValueError, match="changed"):
        page(tmp_path, file.name, record, False)
    with pytest.raises(ValueError, match="metadata API"):
        page(tmp_path, file.name, record, True)
    with pytest.raises(ValueError, match="cache path"):
        page(tmp_path, "../outside", record, False)


def test_onnx_head_exposes_order_ids_and_unresolved_slots():
    index = {
        "source": artist.SOURCE,
        "checked_utc": "2026-12-24",
        "tags": {"first": 10, "second": 20},
        "model_sha256": MODEL_SHA256,
        "mapping_sha256": MAPPING_SHA256,
        "aliases": {"old": "first"},
    }
    head = artist.ArtistHead(index, ["old", "x", "second", "first", "y"])
    session = ort.InferenceSession(
        graph(head, "0" * 64), providers=["CPUExecutionProvider"]
    )
    logits = np.log(np.array([[2, 1, 3, 2, 1], [1, 1, 4, 3, 1]], np.float32))
    scores, ids = session.run(None, {"logits": logits})
    assert json.loads(session.get_modelmeta().custom_metadata_map["artist_tags"]) == [
        "first",
        None,
        "second",
        None,
    ]
    assert list(ids) == [10, 0, 20, 0]
    np.testing.assert_allclose(scores, head.pool(artist.project(logits, 5)), atol=1e-6)
    assert scores.argmax() == 0
