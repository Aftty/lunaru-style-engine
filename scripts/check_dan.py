"""Compare identical CPU predictions without using the exact-file lookup."""

import argparse
import json
import platform
import resource
import time
from hashlib import sha256
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

import numpy as np
from PIL import Image

from lse import __version__, artist
from lse.data import Corpus, resolve
from lse.images import LIMIT, read_image, signature, similar
from lse.kaloscope import MODEL_SHA256, Kaloscope, _rank
from lse.safebooru import VERIFIED, registry
from lse.visual import describe

LEDGER = Path(__file__).resolve().parents[1] / "docs/tyson-eval.json"


def tyson_files(folder, fetch):
    rows = json.loads(LEDGER.read_bytes())
    if fetch:
        folder.mkdir(exist_ok=True, parents=True)
    for row in rows:
        if (row["artist"], row["tag"], row["tag_id"], row["license"], row["use"]) != (
            "Tyson Tan",
            "tyson_tan",
            1201194,
            "CC-BY-SA-4.0",
            "evaluation_only",
        ):
            raise ValueError("unexpected evaluation source")
        path = folder / row["file"]
        url = urlsplit(row["url"])
        if (
            path.parent != folder
            or url.scheme != "https"
            or url.netloc not in ("krita.org", "cdn.kde.org", "tysontan.com")
        ):
            raise ValueError("unapproved image source")
        if fetch and not path.exists():
            time.sleep(1.1)
            request = Request(
                row["url"],
                headers={
                    "User-Agent": "LunaruStyleEngine/2.0 (https://github.com/Aftty/lunaru-style-engine)"
                },
            )
            with urlopen(request, timeout=40) as response:
                raw = response.read(LIMIT + 1)
            if sha256(raw).hexdigest() != row["sha256"]:
                raise ValueError("changed evaluation file")
            with path.open("xb") as out:
                out.write(raw)
        yield resolve(folder.resolve(), row["file"]), row["sha256"], row["tag"]


def metric():
    return {
        "n": 0,
        "top1": 0,
        "top5": 0,
        "shown_correct": 0,
        "shown_wrong": 0,
        "held": 0,
    }


def count(m, truth, ranked, shown):
    m["n"] += 1
    if truth is not None:
        m["top1"] += int(any(r["tag"] == truth and r["rank"] == 1 for r in ranked))
        m["top5"] += int(any(r["tag"] == truth and r["rank"] <= 5 for r in ranked))
    if not shown:
        m["held"] += 1
    elif shown[0]["tag"] == truth:
        m["shown_correct"] += 1
    else:
        m["shown_wrong"] += 1


def compare(outputs, baseline, cohort):
    if (
        baseline.get("cohort_sha256") != cohort
        or baseline.get("model_sha256") != MODEL_SHA256
        or len(baseline["predictions"]) != len(outputs)
    ):
        raise ValueError("expected FP32 results on the identical evaluation cohort")
    pairs = list(zip(outputs, baseline["predictions"], strict=True))
    return {
        "changed_top1": sum(a["ids"][:1] != b["ids"][:1] for a, b in pairs),
        "changed_top5_set": sum(set(a["ids"]) != set(b["ids"]) for a, b in pairs),
        "changed_display": sum(a["shown"] != b["shown"] for a, b in pairs),
        "max_peak_change": max(abs(a["peak"] - b["peak"]) for a, b in pairs),
    }


def check(tags, models, commons, prints, tyson, fetch=False, baseline=None):
    index = registry(tags, artist.HOST)
    guard = index["print_guard"]
    corpus = Corpus(prints)
    if (guard["manifest_sha256"], guard["split_sha256"]) != (
        corpus.id,
        corpus.split_id,
    ):
        raise ValueError("mismatched print training/test split")
    if index["tags"].get("tyson_tan") != 1201194:
        raise ValueError("recheck tyson_tan identity")
    cases = [
        (commons / f"{r['post_id']}.png", r["sha256"], VERIFIED["tag"])
        for r in VERIFIED["posts"]
    ]
    cases.extend(tyson_files(tyson, fetch))
    cases.extend(
        (corpus.root / r["file"], r["sha256"], None) for r in corpus.parts["test"]
    )
    metrics = {
        key: {
            name: metric()
            for name in ("center", "tags", "two_views", "final", "agreement_only")
        }
        for key in ("kasuga", "tyson", "prints", "known")
    }
    start = time.perf_counter()
    model = Kaloscope(models)
    head = artist.ArtistHead(index, model.labels)
    startup = time.perf_counter() - start
    # Warm up with the first fixed sample, excluded from the latency statistics.
    model.predict_views(read_image(*cases[0][:2])[0])
    cohort = sha256(
        tags.read_bytes() + json.dumps([(d, t) for _, d, t in cases]).encode()
    ).hexdigest()
    outputs = []
    refs, timings, seen = {}, [], []
    for path, digest, truth in cases:
        start = time.perf_counter()
        rgb = read_image(path, digest)[0]
        raw = describe(rgb)
        logits = model.predict_views(rgb)
        if logits is None or raw.report["low_information"]:
            raise ValueError("invalid evaluation image")
        scores = artist.project(logits, len(model.labels))
        shown = head.rank(scores, 5, 0.05)[1]
        held = artist.resembles_print(guard, raw.vector)
        timings.append(1000 * (time.perf_counter() - start))
        if truth:
            fp = signature(rgb)
            other = signature(rgb.transpose(Image.Transpose.FLIP_LEFT_RIGHT))
            if any(similar(fp, s) or similar(other, s) for s in seen):
                raise ValueError("repeated evaluation illustration")
            seen.append(fp)
        if path.name in {"9944351.png", "1948.306.jpg"}:
            refs[path.name] = {
                "class_id": int(scores.argmax()),
                "score": float(scores.max()),
                "print_guard": held,
            }
        # Full original label space. No dev3 tag filter or post lookup here.
        center = [
            dict(r, rank=k)
            for k, r in enumerate(_rank(logits[:1], model.labels, 5, 0), 1)
        ]
        single = artist.project(logits[[0, 0]], len(model.labels))
        tagged = head.rank(single, 5, 0)[1]
        ranked = head.rank(scores, 5, 0)[1]
        group = (
            "prints"
            if truth is None
            else ("tyson" if truth == "tyson_tan" else "kasuga")
        )
        full = head.rank(artist.project(logits[[1, 1]], len(model.labels)), 5, 0)[1]
        agreed = bool(tagged and full and tagged[0]["tag"] == full[0]["tag"])
        displayed = [] if held else shown
        outputs.append(
            {
                "ids": [index["tags"][r["tag"]] for r in ranked],
                "shown": index["tags"][displayed[0]["tag"]] if displayed else None,
                "peak": float(head.pool(scores).max()),
            }
        )
        for key in [group, "known"] if truth else [group]:
            m = metrics[key]
            count(m["center"], truth, center, [r for r in center if r["score"] >= 0.05])
            count(m["tags"], truth, tagged, head.rank(single, 5, 0.05)[1])
            count(m["two_views"], truth, ranked, shown)
            count(m["final"], truth, ranked, displayed)
            count(m["agreement_only"], truth, ranked, displayed if agreed else [])
    import onnxruntime as ort

    return {
        "version": __version__,
        "storage": model.storage,
        "model_sha256": model.sha256,
        "model_bytes": (models / "kaloscope.onnx").stat().st_size,
        "runtime": {
            "provider": model.session.get_providers(),
            "ort": ort.__version__,
            "python": platform.python_version(),
            "numpy": np.__version__,
            "machine": platform.machine(),
            "threads": model.session.get_session_options().intra_op_num_threads,
            "warmup_images": 1,
        },
        "cohort_sha256": cohort,
        "predictions": outputs,
        "versus_fp32": compare(outputs, json.loads(baseline.read_bytes()), cohort)
        if baseline
        else None,
        "snapshot_sha256": sha256(tags.read_bytes()).hexdigest(),
        "eval_sha256": sha256(LEDGER.read_bytes()).hexdigest(),
        "min_score": 0.05,
        "print_train": len(guard["vectors"]),
        "threshold": guard["threshold"],
        "reference": refs,
        "results": metrics,
        "images": len(cases),
        "load_seconds": startup,
        "median_ms": float(np.median(timings)),
        "p95_ms": float(np.percentile(timings, 95)),
        "peak_process_mib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024,
    }


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    for k in ("tags", "models", "commons", "prints", "tyson"):
        ap.add_argument(k, type=Path)
    ap.add_argument(
        "--fetch",
        action="store_true",
        help="fetch pinned CC BY-SA 4.0 evaluation files",
    )
    ap.add_argument(
        "--baseline",
        type=Path,
        help="report for FP32 on the same ordered evaluation inputs",
    )
    print(json.dumps(check(**vars(ap.parse_args())), indent=2))
