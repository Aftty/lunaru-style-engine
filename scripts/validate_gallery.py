"""Verify the gallery with held-out images and write local browser test inputs."""

import argparse
import json
import resource
import time
from pathlib import Path

import numpy as np

from lse import gallery
from lse.data import Corpus, resolve


def validate(manifest, path, onnx, parity):
    g = gallery.load_gallery(path)
    corpus = Corpus(manifest)
    parts = {k: gallery.evaluate(g, corpus, k) for k in ("val", "test")}
    examples = []
    times = []
    for row in corpus.parts["test"]:
        file = resolve(corpus.root, row["file"])
        start = time.perf_counter()
        result = gallery.match(g, file)
        times.append((time.perf_counter() - start) * 1000)
        examples.append({"file": str(file), "expected": result})
    with parity.open("x", encoding="utf-8") as f:
        json.dump(examples, f, allow_nan=False)
    perf = {
        "count": len(times),
        "p50_ms": float(np.median(times)),
        "p95_ms": float(np.percentile(times, 95)),
        "peak_rss_mib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024,
    }
    raw, y, _ = gallery.samples(corpus, "test")
    x = gallery.encode(g, raw)
    expected = [x] + [x @ np.array(g[k]).T for k in ("head", "centers", "vectors")]
    from lse.export import session

    model = session(onnx)
    meta = json.loads(model.get_modelmeta().custom_metadata_map["lse"])
    if any(g[k] != v for k, v in meta.items()):
        raise ValueError("gallery and export mismatch")
    outputs = model.run(None, {"features": raw.astype(np.float32)})
    diffs = {}
    for key, actual, ref in zip(
        ["embedding", "scores", "artists", "works"], outputs, expected, strict=True
    ):
        np.testing.assert_allclose(actual, ref, atol=1e-5, rtol=1e-4)
        diffs[key] = float(np.max(np.abs(actual - ref)))
    valid = y >= 0
    a = x[valid]
    pairs = a @ a.T
    mask = y[valid, None] == y[valid]
    same = (
        float(pairs[mask & ~np.eye(len(a), dtype=bool)].mean())
        if mask.sum() > len(a)
        else None
    )
    return {
        **{
            k: g[k]
            for k in (
                "version",
                "manifest_sha256",
                "split_sha256",
                "counts",
                "threshold",
                "selected",
                "trials",
            )
        },
        **parts,
        "gallery_bytes": path.stat().st_size,
        "onnx_bytes": onnx.stat().st_size,
        "onnx_max_errors": diffs,
        "onnx_changed_top1": int((outputs[1].argmax(1) != expected[1].argmax(1)).sum()),
        "same_label_cosine": same,
        "different_label_cosine": float(pairs[~mask].mean()),
        "match": perf,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    for name in ("manifest", "gallery", "onnx", "parity"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    print(
        json.dumps(
            validate(args.manifest, args.gallery, args.onnx, args.parity),
            indent=2,
            ensure_ascii=False,
            allow_nan=False,
        )
    )
