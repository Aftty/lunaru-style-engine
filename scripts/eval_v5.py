"""Benchmark CPU V5 against a pinned evaluation ledger, without matching file IDs."""

import argparse
import json
import platform
import resource
from hashlib import sha256
from pathlib import Path
from time import perf_counter

import numpy as np
import onnxruntime as ort

from lse.data import resolve
from lse.v5 import SNAPSHOT_SHA256, Vision5

if __package__:
    from .v4data import PIN
else:
    from v4data import PIN


def cases(manifest):
    raw = manifest.read_bytes().replace(b"\r\n", b"\n")
    if sha256(raw).hexdigest() != PIN:
        raise ValueError("expected the audited illustration ledger")
    doc = json.loads(raw)
    return [r for r in doc["images"] if r["role"] in ("known", "unknown_test")] + doc[
        "transfer_test"
    ]


def summarize(rows, mode, controls):
    first = [r[mode] for r in rows]
    result = {
        "n": len(rows),
        "ranked": sum(bool(tags) for tags in first),
        "at_005": sum(
            bool(tags) and r[mode + "_peak"] >= 0.05
            for tags, r in zip(first, rows, strict=True)
        ),
    }
    if not controls:
        pairs = list(zip(first, rows, strict=True))
        result.update(
            top1=sum(r["truth"] in tags[:1] for tags, r in pairs),
            top5=sum(r["truth"] in tags for tags, r in pairs),
            correct_at_005=sum(
                r["truth"] in tags[:1] and r[mode + "_peak"] >= 0.05
                for tags, r in pairs
            ),
        )
    return result


def evaluate(model, snapshot, mapping, manifest):
    rows = cases(manifest)
    start = perf_counter()
    engine = Vision5(model, snapshot, mapping)
    startup = perf_counter() - start
    root = manifest.resolve().parent
    engine.analyze(
        resolve(root, rows[0]["file"]), "balanced", expected=rows[0]["sha256"]
    )
    predictions = []
    timings = {"fast": [], "balanced": []}
    groups = {
        "known": [],
        "transfer_test": [],
        "other_illustrations": [],
        "combined": [],
    }
    for r in rows:
        path = resolve(root, r["file"])
        truth = r["label"] if r["role"] != "unknown_test" else None
        if truth and engine.head.index["tags"][truth] != r["tag_id"]:
            raise ValueError("recheck artist tag ID")
        group = r["role"] if truth else "other_illustrations"
        output = {"sha256": r["sha256"], "group": group, "truth": truth}
        for mode, elapsed in timings.items():
            start = perf_counter()
            result = engine.analyze(path, mode, expected=r["sha256"])
            elapsed.append((perf_counter() - start) * 1000)
            choices = result["candidates"]
            output[mode] = [row["tag"] for row in choices]
            output[mode + "_peak"] = choices[0]["score"] if choices else None
        # Strict mode can only remove candidates from the balanced output.
        views = result["view_candidates"]
        agreed = bool(choices) and all(
            views[k] and views[k]["tag"] == choices[0]["tag"]
            for k in ("center", "full")
        )
        output["strict"] = output["balanced"] if agreed else []
        output["strict_peak"] = output["balanced_peak"] if agreed else None
        predictions.append(output)
        groups[group].append(output)
        if truth:
            groups["combined"].append(output)
    return {
        "model": engine.net.sha256,
        "storage": engine.net.storage,
        "model_bytes": model.stat().st_size,
        "snapshot": SNAPSHOT_SHA256,
        "coverage": engine.coverage,
        "ledger": PIN,
        "runtime": {
            "ort_cpu": ort.__version__,
            "python": platform.python_version(),
            "machine": platform.machine(),
            "threads": 2,
            "warmup_balanced": 1,
        },
        "startup_seconds": startup,
        "process_peak_rss_kib_linux": resource.getrusage(
            resource.RUSAGE_SELF
        ).ru_maxrss,
        "p50_p95_full_ms": {
            k: np.percentile(v, [50, 95]).tolist() for k, v in timings.items()
        },
        "results": {
            key: {
                mode: summarize(items, mode, key == "other_illustrations")
                for mode in ("fast", "balanced", "strict")
            }
            for key, items in groups.items()
        },
        "limitations": [
            "Two named artists only. Overlap with upstream training is unknown.",
            "Other illustrations have no verified V5 ground truth. Only candidate emission counts are reported.",
            "Strict results reuse balanced view winners. Timing includes file decoding and visual analysis.",
        ],
        "predictions": predictions,
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for key in ("model", "snapshot", "mapping", "manifest"):
        p.add_argument(key, type=Path)
    print(json.dumps(evaluate(**vars(p.parse_args())), indent=2, allow_nan=False))
