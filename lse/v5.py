"""Local Kaloscope 2.0 inference with the pinned Danbooru V5 artist projection."""

from hashlib import sha256
from pathlib import Path

import numpy as np

from . import artist
from .images import read_image
from .kaloscope import Kaloscope, _preprocess
from .safebooru import candidate, registry
from .visual import describe

SNAPSHOT_SHA256 = "531a5ffdf911090ee929f7600e760ccd3458002eeac1e6d4ce2fc229566757c1"
MODES = ("fast", "balanced", "strict")


def projection(snapshot, labels):
    """Validate coverage by following every model slot through its pooled group."""
    if sha256(snapshot.read_bytes()).hexdigest() != SNAPSHOT_SHA256:
        raise ValueError("wrong V5 tag snapshot")
    index = registry(snapshot, artist.HOST)
    if "print_guard" in index:
        raise ValueError("expected an illustration-only snapshot")
    head = artist.ArtistHead(index, labels)
    reachable = set()
    unmapped = 0
    for i, name in enumerate(head.names):
        members = head.groups[head.dest[i]]
        if i not in members or head.names[members[0]] != name:
            raise ValueError("inconsistent artist projection")
        if name is None:
            if len(members) != 1:
                raise ValueError("pooled unmapped classes")
            unmapped += 1
        else:
            reachable.add(index["tags"][name])
    if (len(labels), unmapped, len(reachable)) != (39261, 200, 39027):
        raise ValueError("unexpected V5 artist coverage")
    return head, {
        "outputs": len(labels),
        "mapped_outputs": len(labels) - unmapped,
        "unmapped_outputs": unmapped,
        "artist_tags": len(reachable),
    }


def rank_views(head, logits, mode="fast", limit=5, min_score=0.0):
    """Average full softmax vectors using the original output denominators."""
    if (
        mode not in MODES
        or logits.shape != (1 if mode == "fast" else 2, len(head.names))
        or not np.isfinite(logits).all()
    ):
        raise ValueError("invalid model outputs or mode")
    scaled = logits.astype(np.float64)
    probs = np.exp(scaled - scaled.max(axis=1, keepdims=True))
    probs /= probs.sum(axis=1, keepdims=True)
    reason, rows = head.rank(probs.mean(axis=0), limit, min_score)

    def enrich(row):
        return {**candidate(row["tag"], head.index["tags"], artist.HOST), **row}

    views = {}
    if rows and len(probs) == 2:
        for key, p in zip(("center", "full"), probs, strict=True):
            _, peak = head.rank(p, 1, 0)
            if mode == "strict" and (not peak or peak[0]["tag"] != rows[0]["tag"]):
                return "view_disagreement", [], {}
            views[key] = (
                enrich(peak[0]) if peak and peak[0]["score"] >= min_score else None
            )
    return reason, [enrich(r) for r in rows], views


class Vision5:
    def __init__(self, model: Path, snapshot: Path, mapping: Path):
        self.net = Kaloscope(model.parent, model=model, mapping=mapping)
        self.head, self.coverage = projection(snapshot, self.net.labels)

    def analyze(
        self, path: Path, mode="fast", limit=5, min_score=0.0, *, expected=None
    ):
        if (
            mode not in MODES
            or type(limit) is not int
            or not 1 <= limit <= 25
            or not 0 <= min_score <= 1
        ):
            raise ValueError("invalid mode, limit or score cutoff")
        rgb, _ = read_image(path, expected)
        visual = describe(rgb).report
        logits = None
        if not visual["low_information"]:
            if mode == "fast":
                tensor = _preprocess(rgb)
                if tensor is not None:
                    logits = self.net.session.run(
                        [self.net.output_name], {self.net.input_name: tensor}
                    )[0]
            else:
                logits = self.net.predict_views(rgb)
        if logits is None:
            reason, rows, per_view = "low_information", [], {}
        else:
            reason, rows, per_view = rank_views(
                self.head, logits, mode, limit, min_score
            )
        return {
            "engine": "Lunaru Vision 5",
            "model": "Kaloscope 2.0 ONNX",
            "model_sha256": self.net.sha256,
            "storage": self.net.storage,
            "source": self.head.index["source"],
            "checked_utc": self.head.index["checked_utc"],
            "coverage": self.coverage,
            "mode": mode,
            "views": 0 if logits is None else len(logits),
            "limit": limit,
            "min_score": min_score,
            "status": "unknown" if reason else "ranked",
            "reason": reason,
            "score_type": artist.SCORE,
            "weak": bool(rows and rows[0]["score"] < 0.05),
            "candidates": rows,
            "view_candidates": per_view,
            "visual": visual,
        }
