"""Run the finished decision path without file matching, including unseen designs."""

import argparse
import json
import resource
import time
from pathlib import Path

import numpy as np
from PIL import Image

from lse.data import resolve
from lse.images import read_image, signature, similar
from lse.safevision import Illustrations, SafeVision


def check(model, manifest):
    net = SafeVision(model)
    c = Illustrations(manifest)
    doc = json.loads(manifest.read_bytes())
    if (c.id, c.split_id) != (net.info["manifest"], net.info["split"]):
        raise ValueError("incorrect split")
    train = {r["sha256"] for r in c.parts["train"]}
    if train != {w["id"] for w in net.info["works"]}:
        raise ValueError("reference leak")
    out = []
    times = []
    sigs = []
    for row in doc["images"]:
        rgb, _ = read_image(resolve(c.root, row["file"]), row["sha256"])
        sigs.append(signature(rgb))
    for r in c.parts["test"] + doc["transfer_test"]:
        rgb, sha = read_image(resolve(c.root, r["file"]), r["sha256"])
        if r["role"] == "transfer_test":
            if r["training_allowed"] is not False or r["use"] != "evaluation_only":
                raise ValueError("expected evaluation only")
            for variant in (rgb, rgb.transpose(Image.Transpose.FLIP_LEFT_RIGHT)):
                sig = signature(variant)
                if any(similar(sig, target) for target in sigs):
                    raise ValueError("near duplicate in additional cohort")
            sigs.append(signature(rgb))
        if sha in train:
            raise ValueError("test image leak")
        start = time.perf_counter()
        result = net.analyze(resolve(c.root, r["file"]))
        times.append((time.perf_counter() - start) * 1000)
        scores = net.infer(rgb)[1]
        out.append(
            {
                "sha256": sha,
                "role": r["role"],
                "truth": r["label"],
                "status": result["status"],
                "top1": net.info["labels"][int(scores.argmax())],
                "shown": next((e["tag"] for e in result["candidates"]), None),
                "metric": result["confidence_metric"],
                "threshold": result["threshold"],
            }
        )
    return {
        "model": net.info["sha256"],
        "p50_p95_full_ms": np.percentile(times, [50, 95]).tolist(),
        "predictions": out,
        "process_peak_rss_kib_linux": resource.getrusage(
            resource.RUSAGE_SELF
        ).ru_maxrss,
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for k in ("model", "manifest"):
        p.add_argument(k, type=Path)
    print(json.dumps(check(**vars(p.parse_args())), indent=2, allow_nan=False))
