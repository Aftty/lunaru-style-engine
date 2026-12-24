"""Validate provenance, artist identity separation and rights gates without network."""

import json
from collections import Counter
from hashlib import sha256

import pytest

from scripts import v3data


def test_pinned_collection_keeps_earlier_print_controls_separate():
    raw = v3data.LEDGER.read_bytes().replace(b"\r\n", b"\n")
    assert sha256(raw).hexdigest() == v3data.PIN
    rows = json.loads(raw)["images"]
    folder = v3data.LEDGER.parent
    earlier = json.loads((folder / "cma-cc0.json").read_bytes())["images"]
    earlier += json.loads((folder / "cma-extra.json").read_bytes())
    for field in ("artist_id", "label", "object_id", "accession", "sha256"):
        assert {r[field] for r in earlier}.isdisjoint(r[field] for r in rows)
    for field in ("object_id", "accession", "file", "sha256"):
        assert len({r[field] for r in rows}) == len(rows)
    authors = {}
    roles = {}
    for row in rows:
        v3data.verify(row)
        assert authors.setdefault(row["artist_id"], row["label"]) == row["label"]
        assert roles.setdefault(row["label"], row["role"]) == row["role"]
    assert len(authors) == len(roles)
    assert Counter(roles.values()) == {"known": 50, "unknown_val": 4, "unknown_test": 4}


def test_invalid_rights_are_rejected_before_download(tmp_path, monkeypatch):
    row = json.loads(v3data.LEDGER.read_bytes())["images"][0]
    for change in (
        {"death_year": 1900},
        {"license": "unknown"},
        {"evidence": ""},
        {"training_allowed": False},
        {"file": "../sample.jpg"},
        {"accession": "../sample"},
    ):
        with pytest.raises(ValueError, match="unverified"):
            v3data.verify(row | change)
    wrong = tmp_path / "unapproved.json"
    wrong.write_bytes(b"{}")
    monkeypatch.setattr(v3data, "LEDGER", wrong)
    with pytest.raises(ValueError, match="rights review"):
        v3data.build(tmp_path / "dataset")
