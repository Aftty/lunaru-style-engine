"""Small-data classifier and train-only retrieval gallery. No external models or services."""

import json
from hashlib import sha256
from pathlib import Path

import numpy as np

from . import __version__
from .data import resolve
from .images import read_image
from .visual import BLOCKS, describe

SCHEMA = "lse.gallery.1"


def unit(x):
    return x / np.maximum(1e-12, np.linalg.norm(x, axis=-1, keepdims=True))


def samples(corpus, part):
    rows = corpus.parts[part]
    features = [
        describe(read_image(resolve(corpus.root, r["file"]), r["sha256"])[0])
        for r in rows
    ]
    ids = {k: i for i, k in enumerate(corpus.labels)}
    return (
        np.stack([f.vector for f in features]),
        np.array([ids.get(r["label"], -1) for r in rows]),
        np.array([f.report["low_information"] for f in features]),
    )


def scale_blocks(centered, texture):
    factors = []
    for i, part in enumerate(np.split(centered, np.cumsum(BLOCKS)[:-1], axis=1)):
        rms = np.sqrt(np.mean(np.sum(part**2, axis=1)))
        weight = (1 - texture) / 4 if i < 4 else texture / 3
        factors.extend([np.sqrt(weight) / max(0.03, rms)] * part.shape[1])
    return np.array(factors)


def solve(x, labels, regularization):
    """Inverse class frequency weighted ridge regression in the smaller space."""
    counts = np.bincount(labels)
    targets = np.eye(len(counts))[labels]
    weights = np.sqrt(len(x) / (len(counts) * counts[labels]))[:, None]
    a, b = x * weights, targets * weights
    if a.shape[0] < a.shape[1]:
        return np.linalg.solve(a @ a.T + regularization * np.eye(len(a)), b).T @ a
    return np.linalg.solve(a.T @ a + regularization * np.eye(a.shape[1]), a.T @ b).T


def confidence(scores, nearest):
    top = np.sort(scores, axis=1)[:, -2:]
    return top[:, 1] - 0.5 * top[:, 0] + nearest


def calibrate(scores, nearest, y, blank):
    """Maximize harmonic mean of known acceptance and unknown rejection using validation only."""
    values = confidence(scores, nearest)
    points = np.unique(values)
    thresholds = np.unique(
        np.maximum(0, np.r_[points[0], (points[1:] + points[:-1]) / 2])
    )
    known = y >= 0
    if not known.any() or known.all():
        raise ValueError("missing validation roles")
    valid = (
        ~blank
        & (scores.max(axis=1) > 0)
        & (np.ptp(np.sort(scores)[:, -2:], axis=1) > 1e-7)
    )

    def accepted(mask):
        arr = np.sort(values[mask & valid])
        return (len(arr) - np.searchsorted(arr, thresholds)) / mask.sum()

    a, r = accepted(known), 1 - accepted(~known)
    quality = 2 * a * r / np.maximum(1e-12, a + r)
    return float(thresholds[quality.argmax()])


def fit(corpus):
    raw, y, blank = samples(corpus, "train")
    if blank.any():
        raise ValueError(
            "low-information training image; remove blank or undersized samples"
        )
    val, vy, vblank = samples(corpus, "val")
    known = vy >= 0
    mean = raw.mean(0)
    trials = []
    for texture in (0.5, 0.8, 0.2):
        scale = scale_blocks(raw - mean, texture)
        x = unit((raw - mean) * scale)
        vx = unit((val - mean) * scale)
        for reg in (0.1, 1.0, 0.01):
            head = solve(x, y, reg)
            s = vx @ head.T
            hits = s.argmax(axis=1) == vy
            macro = float(np.mean([hits[vy == i].mean() for i in np.unique(vy[known])]))
            trials.append(
                {
                    "texture_weight": texture,
                    "ridge": reg,
                    "macro_top1": macro,
                    "top1": float(hits[known].mean()),
                }
            )
    best = max(trials, key=lambda t: (t["macro_top1"], t["top1"]))
    scale = scale_blocks(raw - mean, best["texture_weight"])
    x = unit((raw - mean) * scale)
    head = solve(x, y, best["ridge"])
    vx = unit((val - mean) * scale)
    threshold = calibrate(vx @ head.T, (vx @ x.T).max(axis=1), vy, vblank)
    centers = unit(
        np.stack([x[y == i].mean(axis=0) for i in range(len(corpus.labels))])
    )
    works = [
        {
            "id": r["sha256"],
            "group": sha256(corpus.families[r["sha256"]].encode()).hexdigest(),
            "label": r["label"],
            "accession": r.get("accession"),
        }
        for r in corpus.parts["train"]
    ]
    return {
        "schema": SCHEMA,
        "version": __version__,
        "labels": corpus.labels,
        **corpus.summary(),
        "trials": trials,
        "selected": best,
        "threshold": threshold,
        "mean": mean.tolist(),
        "scale": scale.tolist(),
        "head": head.tolist(),
        "centers": centers.tolist(),
        "vectors": x.tolist(),
        "works": works,
    }


def save(gallery, path: Path):
    path.parent.mkdir(exist_ok=True, parents=True)
    with path.open("x", encoding="utf-8") as f:
        json.dump(
            gallery, f, allow_nan=False, ensure_ascii=False, separators=(",", ":")
        )


def load_gallery(path: Path):
    g = json.loads(path.read_bytes())
    if not isinstance(g, dict) or g.get("schema") != SCHEMA:
        raise ValueError("unsupported gallery")
    labels = g["labels"]
    works = g["works"]
    if (
        g["domain"] not in ("artist", "synthetic")
        or not isinstance(labels, list)
        or not all(isinstance(label, str) and label.strip() for label in labels)
        or len(labels) < 2
        or len(set(labels)) != len(labels)
        or not works
        or not isinstance(works, list)
        or not all(
            isinstance(w, dict)
            and isinstance(w["id"], str)
            and len(w["id"]) == 64
            and isinstance(w["group"], str)
            and "accession" in w
            for w in works
        )
        or set(labels) != {r["label"] for r in works}
        or len({r["id"] for r in works}) != len(works)
        or not np.isfinite(g["threshold"])
        or g["threshold"] < 0
    ):
        raise ValueError("invalid gallery records")
    dim = sum(BLOCKS)
    for name, shape in [
        ("head", (len(labels), dim)),
        ("centers", (len(labels), dim)),
        ("vectors", (len(works), dim)),
        ("scale", (dim,)),
        ("mean", (dim,)),
    ]:
        arr = np.asarray(g[name], dtype=float)
        if (
            arr.shape != shape
            or not np.isfinite(arr).all()
            or np.asarray(g[name]).dtype.kind not in "ufi"
        ):
            raise ValueError(f"invalid gallery {name}")
        if (name == "scale" and (arr <= 0).any()) or (name == "head" and not arr.any()):
            raise ValueError(f"invalid gallery {name}")
    return g


def check_corpus(g, corpus):
    if (
        g["manifest_sha256"] != corpus.id
        or g["split_sha256"] != corpus.split_id
        or g["labels"] != corpus.labels
        or [(w["id"], w["label"]) for w in g["works"]]
        != [(r["sha256"], r["label"]) for r in corpus.parts["train"]]
    ):
        raise ValueError("gallery and corpus mismatch")


def encode(g, raw):
    return unit((raw - np.array(g["mean"])) * np.array(g["scale"]))


def decide(scores, nearest, threshold, blank):
    if blank:
        return "low_information"
    if scores.max() <= 0 or np.ptp(np.sort(scores)[-2:]) <= 1e-7:
        return "ambiguous"
    if confidence(scores[None, :], nearest)[0] < threshold:
        return "below_threshold"
    return None


def neighbors(g, x, digest, limit):
    similarities = np.clip(np.asarray(g["vectors"]) @ x, -1.0, 1.0)
    # Drop the query and its family, including near-identical re-encodes.
    excluded = {
        r["group"]
        for r, s in zip(g["works"], similarities)
        if r["id"] == digest or s >= 0.9999
    }
    results = []
    for i in np.argsort(-similarities, kind="stable"):
        work = g["works"][i]
        if work["group"] in excluded:
            continue
        results.append(
            {
                "id": work["id"],
                "label": work["label"],
                "accession": work["accession"],
                "cosine": float(similarities[i]),
            }
        )
        excluded.add(work["group"])
        if len(results) >= limit:
            break
    return results


def match(g, image, limit=6, compare=None):
    if not 1 <= limit <= 50:
        raise ValueError("limit must be between 1 and 50")
    rgb, digest = read_image(image)
    features = describe(rgb)
    x = encode(g, features.vector)
    scores = np.array(g["head"]) @ x
    blank = features.report["low_information"]
    nearest = float((np.asarray(g["vectors"]) @ x).max())
    reason = decide(scores, nearest, g["threshold"], blank)
    artists = np.clip(np.asarray(g["centers"]) @ x, -1, 1)
    ranked = np.argsort(-scores, kind="stable")[:5]
    result = {
        "engine": __version__,
        "domain": g["domain"],
        "visual": features.report,
        "manifest_sha256": g["manifest_sha256"],
        "status": "unknown" if reason else "ranked",
        "reason": reason,
        "score_type": "ridge_not_authorship_probability",
        "threshold": g["threshold"],
        "evidence": None if blank else float(confidence(scores[None, :], nearest)[0]),
        "candidates": []
        if reason
        else [{"label": g["labels"][i], "score": float(scores[i])} for i in ranked],
        "similar_artists": []
        if blank
        else [
            {"label": g["labels"][i], "cosine": float(artists[i])}
            for i in np.argsort(-artists, kind="stable")[:3]
        ],
        "similar_works": [] if blank else neighbors(g, x, digest, limit),
    }
    if compare:
        other = describe(read_image(compare)[0])
        result["style_cosine"] = (
            None
            if blank or other.report["low_information"]
            else float(np.clip(x @ encode(g, other.vector), -1, 1))
        )
    return result


def evaluate(g, corpus, part="test"):
    check_corpus(g, corpus)
    if part not in ("val", "test"):
        raise ValueError("evaluation requires held-out data")
    raw, y, blank = samples(corpus, part)
    x = encode(g, raw)
    s = x @ np.array(g["head"]).T
    known = y >= 0
    order = np.argsort(-s, axis=1, kind="stable")
    hit = order[:, 0] == y
    nearest = (x @ np.asarray(g["vectors"]).T).max(axis=1)
    accept = np.array(
        [
            decide(row, n, g["threshold"], b) is None
            for row, n, b in zip(s, nearest, blank)
        ]
    )
    search = []
    for i in np.flatnonzero(known):
        found = (
            [] if blank[i] else neighbors(g, x[i], corpus.parts[part][i]["sha256"], 5)
        )
        search.append([w["label"] == g["labels"][y[i]] for w in found])
    rows = {}
    for label, name in enumerate(g["labels"]):
        mask = y == label
        rows[name] = {
            "count": int(mask.sum()),
            "top1": float(hit[mask].mean()),
            "rejected": int((~accept[mask]).sum()),
            "correct_accepted": int((hit[mask] & accept[mask]).sum()),
        }
    return {
        "split": part,
        "known": int(known.sum()),
        "unknown": int((~known).sum()),
        "top1": float(hit[known].mean()),
        "macro_top1": float(np.mean([r["top1"] for r in rows.values()])),
        "top5": float((order[known, :5] == y[known, None]).any(1).mean())
        if len(rows) >= 5
        else None,
        "known_rejection": float((~accept[known]).mean()),
        "unknown_rejection": float((~accept[~known]).mean()),
        "accepted_correct_rate": float((accept[known] & hit[known]).mean()),
        "retrieval_hit_at_1": float(np.mean([any(a[:1]) for a in search])),
        "retrieval_hit_at_5": float(np.mean([any(a) for a in search])),
        "by_label": rows,
    }
