"""Check frozen v3 weights on disjoint artists, retrieval and evaluation-only illustrations."""

import argparse
import json
import time
from pathlib import Path

import numpy as np

from lse.data import Corpus
from lse.images import read_image
from lse.safebooru import VERIFIED
from lse.vision import Vision

try:
    from .check_dan import tyson_files
except ImportError:
    from check_dan import tyson_files


def check(model, manifest, commons, tyson, old):
    v = Vision(model)
    corpus = Corpus(manifest)
    extra = Corpus(old)
    if (corpus.id, corpus.split_id) != (v.info["manifest"], v.info["split"]):
        raise ValueError("model and training/evaluation splits differ")
    if {r["label"] for s in extra.parts.values() for r in s} & {
        r["label"] for s in corpus.parts.values() for r in s
    }:
        raise ValueError("additional controls contain a known artist")
    if v.controls is not None and (
        v.info["controls"]["manifest"],
        v.info["controls"]["split"],
    ) != (extra.id, extra.split_id):
        raise ValueError("negative split mismatch")
    times = []
    retrieval = [0, 0]
    known = unknown = shown = correct = held = 0
    for row in corpus.parts["test"]:
        start = time.perf_counter()
        res = v.analyze_rgb(*read_image(corpus.root / row["file"], row["sha256"]))
        times.append((time.perf_counter() - start) * 1000)
        if row["role"] == "known":
            known += 1
            for i, k in enumerate([1, 5]):
                retrieval[i] += int(
                    any(t["artist"] == row["label"] for t in res["related"][:k])
                )
            if res["status"] == "ranked":
                shown += 1
                correct += int(res["candidates"][0]["artist"] == row["label"])
        else:
            unknown += 1
            held += int(res["status"] == "unknown")

    def negative(rows):
        count = accepted = 0
        for path, digest in rows:
            accepted += int(
                v.analyze_rgb(*read_image(path, digest))["status"] == "ranked"
            )
            count += 1
        return {"n": count, "false_accepts": accepted}

    return {
        "sha256": v.info["sha256"],
        "control_sha256": v.info.get("controls", {}).get("sha256"),
        "test": {
            "known": known,
            "shown": shown,
            "correct": correct,
            "unknown": unknown,
            "unknown_held": held,
        },
        "nearest_works_same_artist_at_1_5": retrieval,
        "p50_p95_analyze_ms": np.percentile(times, [50, 95]).tolist(),
        "extra_cc0_test": {
            role: negative(
                (extra.root / r["file"], r["sha256"])
                for r in extra.parts["test"]
                if r["role"] == role
            )
            for role in ("known", "unknown_test")
        },
        "kasuga": negative(
            (commons / f"{r['post_id']}.png", r["sha256"]) for r in VERIFIED["posts"]
        ),
        "tyson": negative((p, h) for p, h, _ in tyson_files(tyson, False)),
    }


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    for name in ("model", "manifest", "commons", "tyson", "old"):
        cli.add_argument(name, type=Path)
    print(json.dumps(check(**vars(cli.parse_args())), indent=2, allow_nan=False))
