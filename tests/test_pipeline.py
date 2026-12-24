import json
import subprocess
import sys
from hashlib import sha256

import pytest
import torch
from PIL import Image

from lse.data import Corpus
from lse.images import read_image, tensor
from lse.model import analyze, approved_weights, load
from lse.train import calibrate, checked_test, metrics, train
from scripts.fixture import generate


@pytest.fixture(scope="session")
def demo(tmp_path_factory):
    torch.set_num_threads(2)
    root = tmp_path_factory.mktemp("assets") / "demo"
    generate(root, 8)
    return root / "manifest.json"


def changed(demo, edit):
    doc = json.loads(demo.read_text())
    edit(doc["images"])
    path = demo.parent / "changed.json"
    path.write_text(json.dumps(doc))
    return path


@pytest.mark.parametrize(
    "key,bad",
    [
        ("license", "unknown"),
        ("source", ""),
        ("evidence", "  "),
        ("training_allowed", "true"),
        ("training_allowed", False),
        ("sha256", "bad"),
        ("file", "../x.png"),
        ("role", "unknown_test"),
    ],
)
def test_denied(demo, key, bad):
    with pytest.raises(ValueError):
        Corpus(changed(demo, lambda rows: rows[0].update({key: bad})))


def test_repeat_and_reencoding(demo):
    def update(rows):
        a = rows[0]
        new = demo.parent / "copy.jpg"
        with Image.open(demo.parent / a["file"]) as im:
            im.save(new, quality=96)
        rows.append(dict(a, group="exact"))
        rows.append(
            dict(
                a,
                group="lossy",
                file=new.name,
                sha256=sha256(new.read_bytes()).hexdigest(),
            )
        )
        rows[1]["group"] = "exact"

    corpus = Corpus(changed(demo, update))
    assert corpus.removed == 1
    split = {r["file"]: k for k, rows in corpus.parts.items() for r in rows}
    assert split["dots-000.png"] == split["dots-001.png"] == split["copy.jpg"]


def test_ambiguous_duplicate(demo):
    with pytest.raises(ValueError, match="conflicting"):
        Corpus(changed(demo, lambda rows: rows.append(dict(rows[0], label="rings"))))


def test_split_isolation(demo):
    a, b = Corpus(demo), Corpus(demo)
    assert a.parts == b.parts
    train, val, test = (
        {r["group"] for r in a.parts[k]} for k in ("train", "val", "test")
    )
    assert not (train & val or train & test or val & test)
    assert all(r["role"] == "known" for r in a.parts["train"])
    assert {r["label"] for r in a.parts["val"]} - set(a.labels) == {"triangles"}
    assert {r["label"] for r in a.parts["test"]} - set(a.labels) == {"waves"}


def test_no_independent_split(demo):
    def edit(rows):
        for r in rows:
            r["group"] = r["label"]

    with pytest.raises(ValueError, match="independent"):
        Corpus(changed(demo, edit))


def test_transparency_padding_exif(tmp_path):
    path = tmp_path / "rgba.png"
    Image.new("RGBA", (30, 10), (255, 0, 0, 0)).save(path)
    rgb, _ = read_image(path)
    assert rgb.getpixel((0, 0)) == (255, 255, 255)
    exif = Image.Exif()
    exif[274] = 6
    Image.new("L", (30, 10), 0).save(path, exif=exif)
    assert read_image(path)[0].size == (10, 30)
    x = tensor(path, "tiny")
    assert x.shape == (3, 96, 96) and x.dtype == torch.float32
    assert (x[:, 48, 0] > 0).all() and (x[:, 48, 48] < 0).all()


def test_bad_or_animated(tmp_path):
    file = tmp_path / "bad.png"
    file.write_bytes(b"arbitrary data")
    with pytest.raises(ValueError):
        read_image(file)
    Image.new("RGB", (12, 12)).save(
        file, save_all=True, append_images=[Image.new("RGB", (12, 12), "red")]
    )
    with pytest.raises(ValueError, match="animated"):
        read_image(file)


def test_untrained_cli(tmp_path):
    p = subprocess.run(
        [sys.executable, "-m", "lse", "infer", str(tmp_path / "missing.pt"), "x.png"],
        check=False,
        capture_output=True,
    )
    assert p.returncode == 2 and not p.stdout and "error" in json.loads(p.stderr)


def test_bad_checkpoint(tmp_path):
    file = tmp_path / "bad.pt"
    file.write_bytes(b"bad")
    with pytest.raises(ValueError):
        load(file)


def test_unknown_calibration():
    s = torch.tensor([[0.7, 0.4], [0.1, 0.8], [0.2, 0.1], [0.1, 0.4]])
    y = torch.tensor([0, 1, -1, -1])
    cut = calibrate(s, y)
    assert 0.4 < cut < 0.7
    metrics_out = metrics(torch.eye(4), s, y, cut)
    assert metrics_out["unknown_rejection"] == 1 and metrics_out["top5"] is None
    assert metrics_out["known_rejection"] == 0 and metrics_out["top1"] == 1


@pytest.fixture(scope="session")
def fit(demo):
    corpus = Corpus(demo)
    path = demo.parent / "fit.pt"
    meta = train(corpus, path, epochs=3)
    return path, meta, corpus


def test_infer_and_unknown(fit, demo):
    path, meta, corpus = fit
    img = demo.parent / "tiles-000.png"
    result = analyze(path, img, img, True)
    assert len(result["embedding"]) == 64
    assert result["style_cosine"] == pytest.approx(1, abs=1e-6)
    assert result["domain"] == "synthetic"
    assert "probability" not in result
    for status, threshold in [("unknown", 1.0), ("ranked", -1.0)]:
        state = torch.load(path, weights_only=True)
        state["meta"]["threshold"] = threshold
        custom = path.with_name(f"{status}.pt")
        torch.save(state, custom)
        result = analyze(custom, img)
        assert result["status"] == status
        assert len(result["candidates"]) == (0 if threshold == 1 else 5)
    with pytest.raises(ValueError):
        checked_test(corpus, dict(meta, manifest_sha256="changed"))


def test_weights_require_approval(tmp_path):
    path = tmp_path / "invalid.json"
    path.write_text('{"training_allowed":false}')
    with pytest.raises(ValueError):
        approved_weights(path)


def test_onnx(fit, demo):
    from lse.export import export

    path, _, corpus = fit
    report = export(corpus, path, demo.parent / "models")
    assert report["fp32"]["max_score_error"] < 1e-5
    assert report["fp32"]["changed_top1"] == 0
    for mode in ("fp16", "int8"):
        assert report[mode]["bytes"] < report["fp32"]["bytes"]
        assert 0 <= report[mode]["top1"] <= 1


def test_mirror_group(demo):
    def update(rows):
        a = rows[0]
        new = demo.parent / "mirror.png"
        with Image.open(demo.parent / a["file"]) as im:
            im.transpose(Image.Transpose.FLIP_LEFT_RIGHT).save(new)
        rows.append(
            dict(
                a,
                group="flip",
                file=new.name,
                sha256=sha256(new.read_bytes()).hexdigest(),
            )
        )

    corpus = Corpus(changed(demo, update))
    split = {r["file"]: k for k, rows in corpus.parts.items() for r in rows}
    assert split["dots-000.png"] == split["mirror.png"]


def test_ledger_import(tmp_path):
    import csv

    from scripts.prepare import prepare

    root = tmp_path / "demo"
    generate(root, 5)
    (root / "manifest.json").rename(root / "original.json")
    rows = json.loads((root / "original.json").read_text())["images"]
    ledger = root / "approved.csv"
    with ledger.open("w") as output:
        writer = csv.DictWriter(output, fieldnames=list(rows[0]))
        writer.writeheader()
        for r in rows:
            writer.writerow(dict(r, training_allowed="true"))
    report = prepare(ledger)
    assert report["counts"]["test"]["known"] == 6
    assert set(json.loads((root / "splits.json").read_text())) == {
        "train",
        "val",
        "test",
    }


def test_frozen_backbone_wiring(tmp_path, demo):
    # One local supervised update exercises transfer without obtaining external weights.
    from torchvision.models import mobilenet_v3_small

    corpus = Corpus(demo)
    base = mobilenet_v3_small(weights=None)
    x, y = next(
        iter(
            torch.utils.data.DataLoader(
                corpus.dataset("train", "mobilenet_v3_small"), batch_size=4
            )
        )
    )
    loss = torch.nn.functional.cross_entropy(base(x), y)
    loss.backward()
    torch.optim.SGD(base.parameters(), lr=0.001).step()
    file = tmp_path / "base.pt"
    torch.save(base.state_dict(), file)
    ledger = tmp_path / "weights.json"
    ledger.write_text(
        json.dumps(
            {
                "file": file.name,
                "sha256": sha256(file.read_bytes()).hexdigest(),
                "source": "local:test",
                "license": "MIT",
                "training_allowed": True,
                "evidence": "synthetic test on training split",
            }
        )
    )
    path = tmp_path / "frozen.pt"
    train(corpus, path, epochs=1, weights=ledger)
    loaded, meta = load(path)
    assert meta["arch"] == "mobilenet_v3_small"
    for k, v in base.features.state_dict().items():
        assert torch.equal(v, loaded.features.state_dict()[k])


def test_cma_ledger_and_cache_rejection(tmp_path):
    from pathlib import Path

    from scripts.cma import build

    ledger = Path(__file__).parents[1] / "docs" / "cma-cc0.json"
    rows = json.loads(ledger.read_text(encoding="utf-8"))["images"]
    assert len(rows) == len({r["sha256"] for r in rows}) == 119
    assert all(
        r["license"] == "CC0-1.0" and r["training_allowed"] is True for r in rows
    )
    (tmp_path / rows[0]["file"]).write_bytes(b"changed")
    with pytest.raises(ValueError, match="review updated image"):
        build(tmp_path / "out", tmp_path)
