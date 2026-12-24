"""Add a disjoint set of train-only negative exemplars to a frozen Vision model."""

import argparse
import base64
import hashlib
import json
from pathlib import Path

import numpy as np
from PIL import Image

from lse.data import Corpus
from lse.images import read_image, signature, similar
from lse.vision import Vision


def check_disjoint(known, controls):
    rows = [r for part in known.parts.values() for r in part]
    other = [r for part in controls.parts.values() for r in part]
    for field in ("label", "group", "sha256", "artist_id", "object_id"):
        values = {r[field] for r in rows if field in r}
        if any(r.get(field) in values for r in other):
            raise ValueError("control overlap: " + field)
    # Also reject near-duplicates, including horizontal flips.
    seen = []
    for r in controls.parts["train"]:
        rgb, _ = read_image(controls.root / r["file"], r["sha256"])
        seen.extend(
            [signature(rgb), signature(rgb.transpose(Image.Transpose.FLIP_LEFT_RIGHT))]
        )
    for r in rows:
        sig = signature(read_image(known.root / r["file"], r["sha256"])[0])
        if any(similar(sig, s) for s in seen):
            raise ValueError("control near duplicate")


def attach(model, manifest, controls, output):
    net = Vision(model)
    known, negatives = Corpus(manifest), Corpus(controls)
    if (net.info["manifest"], net.info["split"]) != (known.id, known.split_id):
        raise ValueError("model and dataset mismatch")
    if known.domain != negatives.domain or "controls" in net.info:
        raise ValueError("incompatible control set")
    check_disjoint(known, negatives)
    bank = []
    for r in negatives.parts["train"]:
        rgb, _ = read_image(negatives.root / r["file"], r["sha256"])
        bank.append(net.infer(rgb)[0])
    raw = np.asarray(bank, dtype="<f4").tobytes()
    record = {
        "manifest": negatives.id,
        "split": negatives.split_id,
        "count": len(bank),
        "sha256": hashlib.sha256(raw).hexdigest(),
    }
    net.info["controls"] = {**record, "vectors": base64.b64encode(raw).decode("ascii")}
    with output.open("x", encoding="utf8") as stream:
        json.dump(net.info, stream, ensure_ascii=False, allow_nan=False, indent=2)
    return record


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("model", "manifest", "controls", "output"):
        parser.add_argument(name, type=Path)
    print(json.dumps(attach(**vars(parser.parse_args())), indent=2))
