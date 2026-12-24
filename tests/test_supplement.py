"""The locked test set, creator rights and upstream bytes are independent checks."""

import json
from hashlib import md5, sha256
from pathlib import Path

import pytest
from PIL import Image

from lse import gallery
from lse.data import Corpus
from scripts import danbooru
from scripts.compare import compare
from scripts.fixture import generate


@pytest.fixture()
def fixture(tmp_path):
    directory = tmp_path / "data"
    generate(directory, 7)
    return directory / "manifest.json"


def edit(path, extras=(), **fields):
    data = json.loads(path.read_bytes())
    data.update(fields)
    data["images"][:0] = extras
    modified = path.with_name("changed.json")
    modified.write_text(json.dumps(data))
    return Corpus(modified)


def test_preserve_original_partitions(fixture):
    before = Corpus(fixture)
    first = before.parts["train"][0]
    path = fixture.with_name("more.png")
    Image.new("RGB", (32, 32), "red").save(path)
    entry = dict(
        first,
        group="new",
        file=path.name,
        sha256=sha256(path.read_bytes()).hexdigest(),
        train_only=True,
    )
    new = edit(fixture, [entry, dict(first, train_only=True)])
    assert new.parts["train"] == before.parts["train"] + [entry]
    assert new.removed == 1
    for key in ("val", "test"):
        assert new.parts[key] == before.parts[key]


@pytest.mark.parametrize("key", ["val", "test"])
def test_no_held_out_copy(fixture, key):
    before = Corpus(fixture)
    row = next(r for r in before.parts[key] if r["role"] == "known")
    with pytest.raises(ValueError, match="held-out"):
        edit(fixture, [dict(row, group="try", train_only=True)])
    # A mirrored image has a new digest and an unrelated declared group.
    other = fixture.with_name("mirror.png")
    with Image.open(fixture.parent / row["file"]) as im:
        im.transpose(Image.Transpose.FLIP_LEFT_RIGHT).save(other)
    mirrored = dict(
        row,
        group="novel",
        train_only=True,
        file=other.name,
        sha256=sha256(other.read_bytes()).hexdigest(),
    )
    with pytest.raises(ValueError, match="held-out"):
        edit(fixture, [mirrored])


def test_bridge_and_bad_flags(fixture):
    c = Corpus(fixture)
    train = c.parts["train"][0]
    held = next(r for r in c.parts["val"] if r["label"] == train["label"])
    with pytest.raises(ValueError, match="bridges"):
        edit(fixture, [dict(held, group=train["group"], train_only=True)])
    for r in [
        dict(train, train_only="false"),
        dict(
            next(r for r in c.parts["val"] if r["role"] == "unknown_val"),
            train_only=True,
        ),
    ]:
        with pytest.raises(ValueError, match="train_only"):
            edit(fixture, [r])
    with pytest.raises(ValueError, match="split_order"):
        edit(fixture, split_order=c.labels[:-1])


def test_compare_refuses_different_holdouts(fixture):
    c = Corpus(fixture)
    model = gallery.fit(c)
    result = compare(c, model, c, model)
    assert result["before"] == result["after"]
    assert result["wrong_to_correct"] == result["correct_to_wrong"] == 0
    changed = edit(fixture, split_order=list(reversed(c.labels)))
    with pytest.raises(ValueError, match="partitions"):
        compare(c, model, changed, model)


def test_rights_review_cannot_be_extended_silently(tmp_path, monkeypatch):
    rows = danbooru.reviewed()
    assert (
        len(rows)
        == len({r["sha256"] for r in rows})
        == len({r["post_id"] for r in rows})
        == 12
    )
    assert all(
        r["evidence"].startswith("https://commons.wikimedia.org/w/index.php?oldid=")
        and r["post"] == f"https://danbooru.donmai.us/posts/{r['post_id']}"
        and r["title"]
        and r["label"] == "Kasuga"
        for r in rows
    )
    ledger = tmp_path / "unreviewed.json"
    rows[0]["training_allowed"] = False
    ledger.write_text(json.dumps(rows))
    monkeypatch.setattr(danbooru, "LEDGER", ledger)
    with pytest.raises(ValueError, match="rights review"):
        danbooru.build(tmp_path / "out")
    assert not (tmp_path / "out").exists()


def test_cache_checks_both_identifiers(tmp_path):
    record = danbooru.reviewed()[0]
    content = b"changed"
    (tmp_path / record["file"]).write_bytes(content)
    with pytest.raises(ValueError, match="recheck"):
        danbooru.build(tmp_path / "out", tmp_path)
    assert not (tmp_path / "out" / "credits.json").exists()
    for k, v in (
        ("original_md5", md5(content, usedforsecurity=False).hexdigest()),
        ("sha256", sha256(content).hexdigest()),
    ):
        with pytest.raises(ValueError, match="recheck"):
            danbooru.retrieve(dict(record, **{k: v}), tmp_path)


def test_extra_ledger():
    docs = Path(__file__).parents[1] / "docs"
    original = json.loads((docs / "cma-cc0.json").read_bytes())["images"]
    rows = json.loads((docs / "cma-extra.json").read_bytes())
    existing = {r["label"] for r in original if r["role"] == "known"}
    assert len(rows) == 68
    assert len({r["sha256"] for r in original + rows}) == 187
    assert all(
        r["train_only"] is True
        and r["license"] == "CC0-1.0"
        and r["role"] == "known"
        and r["training_allowed"] is True
        and r["label"] in existing
        for r in rows
    )
