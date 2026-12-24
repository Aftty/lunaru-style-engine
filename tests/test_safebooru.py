"""Offline checks for Safebooru evidence and Kaloscope candidate filtering."""

import json
import socket
from hashlib import sha256
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import parse_qs, urlsplit

import pytest
from PIL import Image

from lse import safebooru as safe

HOST = "https://safebooru.donmai.us"
KASUGA = "kasuga_(kasuga39)"
TAGS = {KASUGA: 1433142, "utagawa_hiroshige": 2308414}
RANKS = [
    {"tag": KASUGA, "class_id": 2, "score": 0.49},
    {"tag": "unverified", "class_id": 8, "score": 0.28},
    {"tag": "utagawa_hiroshige", "class_id": 1, "score": 0.12},
]


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    def blocked(*args, **kwargs):
        pytest.fail("local artist resolution attempted network access")

    monkeypatch.setattr(socket, "getaddrinfo", blocked)
    monkeypatch.setattr(socket.socket, "connect", blocked)


@pytest.fixture
def index():
    return {"source": HOST + "/tags", "checked_utc": "2026-12-24", "tags": TAGS.copy()}


@pytest.fixture
def picture(tmp_path):
    p = tmp_path / "query.png"
    image = Image.new("RGB", (64, 64), "white")
    image.paste("navy", (10, 20, 50, 60))
    image.save(p)
    return p


def test_url_contains_single_encoded_query_and_rating_filter():
    assert safe.tag_url(KASUGA) == HOST + "/posts?tags=kasuga_%28kasuga39%29+rating%3Ag"
    name = "作家+&/#?%="
    link = urlsplit(safe.tag_url(name))
    assert (
        link.netloc == "safebooru.donmai.us"
        and link.path == "/posts"
        and not link.fragment
    )
    assert parse_qs(link.query) == {"tags": [name + " rating:g"]}


def test_registry_pinned_identity_and_schema(tmp_path, index):
    path = tmp_path / "tags.json"
    path.write_text(json.dumps(index))
    assert safe.registry(path) == index
    for patch in (
        {"source": "https://danbooru.donmai.us/tags"},
        {"checked_utc": "2026-02-30"},
        {"tags": []},
        {"tags": {}},
        {"tags": {"fake": 1}},
        {"tags": {KASUGA: 7400}},
        {"tags": {**TAGS, "duplicate": 1433142}},
    ):
        path.write_text(json.dumps(index | patch))
        with pytest.raises(ValueError):
            safe.registry(path)
    for tag in (
        "",
        "A",
        "a b",
        "a\x00",
        "~a",
        "-a",
        "a*",
        "rating:g",
        "a##b",
        "x" * 256,
    ):
        path.write_text(json.dumps(index | {"tags": {**TAGS, tag: 10}}))
        with pytest.raises(ValueError):
            safe.registry(path)
    for bad_id in (0, -1, False, True, 1.5, "4", None):
        path.write_text(json.dumps(index | {"tags": {**TAGS, "x": bad_id}}))
        with pytest.raises(ValueError):
            safe.registry(path)


def test_all_pinned_posts_match_reviewed_files():
    ledger = Path(__file__).resolve().parents[1] / "docs" / "danbooru-commons.json"
    reviewed = json.loads(ledger.read_bytes())
    identities = {r["post_id"]: (r["sha256"], r["original_md5"]) for r in reviewed}
    artist = safe.VERIFIED
    assert artist["tag"] == KASUGA and artist["tag_id"] == TAGS[KASUGA]
    assert (
        artist["artist_id"] == 7400 and artist["artist_url"] == HOST + "/artists/7400"
    )
    assert artist["category"] == 1 and artist["deprecated"] is False
    posts = artist["posts"]
    assert len(posts) == len(identities) == len({p["sha256"] for p in posts}) == 12
    assert {p["post_id"]: (p["sha256"], p["original_md5"]) for p in posts} == identities
    for post in posts:
        assert post["rating"] == "g" and post["status"] == "active"
        assert post["url"] == f"{HOST}/posts/{post['post_id']}"


def test_exact_digest_has_evidence_without_score_or_model(index, picture, monkeypatch):
    post = dict(
        safe.VERIFIED["posts"][0], sha256=sha256(picture.read_bytes()).hexdigest()
    )
    monkeypatch.setitem(safe.VERIFIED, "posts", [post])
    monkeypatch.setattr(
        safe, "Kaloscope", lambda _: pytest.fail("exact match ran inference")
    )
    result = safe.analyze(picture, index, models=picture.parent)
    assert result["status"] == "exact_post" and result["score_type"] is None
    (item,) = result["candidates"]
    assert item["tag"] == KASUGA and item["tag_id"] == 1433142
    assert item["post_id"] == post["post_id"] and item["post_url"] == post["url"]
    assert "score" not in item and "class_id" not in item
    # A changed byte stream with identical pixels must lose exact evidence.
    with Image.open(picture) as image:
        image.load()
        image.save(picture, compress_level=0)
    assert safe.analyze(picture, index)["reason"] == "model_required"


def test_unknown_without_model_or_informative_pixels(picture, index, monkeypatch):
    result = safe.analyze(picture, index)
    assert result["status"] == "unknown" and result["reason"] == "model_required"
    assert result["candidates"] == []
    Image.new("RGB", (32, 32), "white").save(picture)
    monkeypatch.setattr(safe, "Kaloscope", lambda _: pytest.fail("blank ran inference"))
    result = safe.analyze(picture, index, models=picture.parent)
    assert result["status"] == "unknown" and result["reason"] == "low_information"
    assert not result["candidates"]


def test_unverified_winner_is_never_replaced(picture, index, monkeypatch):
    assert safe.resolve_ranks([], TAGS) == ("no_clear_match", [])

    def fake_model(_):
        return SimpleNamespace(rank=lambda *args: RANKS[1:])

    monkeypatch.setattr(safe, "Kaloscope", fake_model)
    result = safe.analyze(picture, index, models=picture.parent)
    assert result["status"] == "unknown" and result["reason"] == "unverified_top_tag"
    assert result["candidates"] == []


def test_filtered_results_keep_model_ranks_scores_and_ids(picture, index, monkeypatch):
    def rank(image, limit, min_score):
        assert (image.mode, image.size, limit, min_score) == ("RGB", (64, 64), 3, 0.1)
        return RANKS

    monkeypatch.setattr(safe, "Kaloscope", lambda _: SimpleNamespace(rank=rank))
    result = safe.analyze(picture, index, models=picture.parent, limit=3, min_score=0.1)
    assert result["status"] == "ranked" and result["reason"] is None
    assert result["score_type"] == "softmax_not_authorship_probability"
    assert [r["rank"] for r in result["candidates"]] == [1, 3]
    for item in result["candidates"]:
        source = RANKS[item["rank"] - 1]
        assert (
            item["class_id"] == source["class_id"] and item["score"] == source["score"]
        )
        assert item["tag_id"] == TAGS[source["tag"]] and item["url"] == safe.tag_url(
            source["tag"]
        )
        assert "post_id" not in item and "post_url" not in item


def test_invalid_rank_parameters(picture, index):
    for limit, min_score in (
        (True, 0.5),
        (0, 0),
        (26, 0),
        (1, -0.01),
        (1, 1.01),
        (1, float("nan")),
    ):
        with pytest.raises(ValueError):
            safe.analyze(picture, index, limit=limit, min_score=min_score)


def test_tagged_ledger_keeps_permission_gate(tmp_path, index):
    import csv

    from scripts.fixture import generate
    from scripts.prepare import prepare

    root = tmp_path / "csv"
    generate(root, 5)
    original = root / "manifest.json"
    records = json.loads(original.read_bytes())["images"]
    original.rename(root / "source.json")
    ledger = root / "records.csv"
    snapshot = root / "tags.json"

    def write(allowed):
        with ledger.open("w") as f:
            writer = csv.DictWriter(f, fieldnames=list(records[0]))
            writer.writeheader()
            for r in records:
                writer.writerow(dict(r, training_allowed=allowed))

    write("true")
    snapshot.write_text(json.dumps(index))
    with pytest.raises(ValueError, match="exact Safebooru"):
        prepare(ledger, snapshot)
    index["tags"].update(
        {label: i for i, label in enumerate(sorted({r["label"] for r in records}), 1)}
    )
    snapshot.write_text(json.dumps(index))
    write("false")
    with pytest.raises(ValueError, match="approval"):
        prepare(ledger, snapshot)
    write("true")
    prepare(ledger, snapshot)
    out = json.loads(original.read_bytes())
    assert out["artist_tags"]["source"] == index["source"]
    assert all(index["tags"][r["label"]] == r["tag_id"] for r in out["images"])
