"""Exercise local tag lookup and CPU model inference independently, with no training."""

import argparse
import json
import resource
import time
from hashlib import sha256
from pathlib import Path

import numpy as np

from lse import __version__
from lse.data import CMA_MANIFESTS, Corpus
from lse.kaloscope import MAPPING_SHA256, MODEL_SHA256, Kaloscope
from lse.safebooru import VERIFIED, analyze, registry, resolve_ranks


def check(tags, models, commons, prints):
    index = registry(tags)
    corpus = Corpus(prints)
    if corpus.id not in CMA_MANIFESTS:
        raise ValueError("expected reviewed print controls")
    start = time.perf_counter()
    model = Kaloscope(models)
    startup = time.perf_counter() - start
    references = {}
    timings = []
    counts = {
        "exact_posts": 0,
        "model_top1": 0,
        "model_top5": 0,
        "presented_correct": 0,
        "presented_wrong": 0,
        "held": 0,
    }

    def predict(path):
        start = time.perf_counter()
        rows = model.rank(path)
        timings.append((time.perf_counter() - start) * 1000)
        if path.name in {"9944351.png", "1948.306.jpg"}:
            references[path.name] = {key: rows[0][key] for key in ("class_id", "score")}
        return rows, resolve_ranks(
            [r for r in rows if r["score"] >= 0.05], index["tags"]
        )

    for post in VERIFIED["posts"]:
        path = commons / (str(post["post_id"]) + ".png")
        exact = analyze(path, index)
        if (
            exact["status"] != "exact_post"
            or exact["candidates"][0]["post_id"] != post["post_id"]
        ):
            raise ValueError("missing exact file match")
        counts["exact_posts"] += 1
        # Deliberately bypass lookup for this second check. No credit for a digest hit.
        rows, (_, shown) = predict(path)
        matches = [r["tag"] == VERIFIED["tag"] for r in rows]
        counts["model_top1"] += int(any(matches[:1]))
        counts["model_top5"] += int(any(matches))
        if not shown:
            counts["held"] += 1
        elif shown[0]["tag"] == VERIFIED["tag"]:
            counts["presented_correct"] += 1
        else:
            counts["presented_wrong"] += 1
    control = {}
    for r in corpus.parts["test"]:
        _, (reason, shown) = predict(corpus.root / r["file"])
        key = reason or "ranked"
        control[key] = control.get(key, 0) + 1
    return {
        "version": __version__,
        "model_sha256": MODEL_SHA256,
        "mapping_sha256": MAPPING_SHA256,
        "snapshot_sha256": sha256(tags.read_bytes()).hexdigest(),
        "tags": len(index["tags"]),
        "classes": len(model.labels),
        "matched_classes": len(index["tags"].keys() & set(model.labels)),
        "min_score": 0.05,
        "kasuga": counts,
        "print_controls": control,
        "model_load_s": startup,
        "images": len(timings),
        "reference": references,
        "p50_ms": float(np.median(timings)),
        "p95_ms": float(np.percentile(timings, 95)),
        "peak_process_mib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024,
    }


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    for arg in ("tags", "models", "commons", "prints"):
        cli.add_argument(arg, type=Path)
    args = cli.parse_args()
    print(
        json.dumps(check(args.tags, args.models, args.commons, args.prints), indent=2)
    )
