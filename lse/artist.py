"""Danbooru tag projection, two-view inference and a narrow print rejection model."""

import re
from collections import defaultdict

import numpy as np

from .kaloscope import MAPPING_SHA256, MODEL_SHA256

HOST = "https://danbooru.donmai.us"
SOURCE = HOST + "/tags"
SCHEMA = "lse-danbooru-v1"
SCORE = "artist_softmax_not_authorship_probability"


def validate(index, valid_name):
    if (
        index.get("schema"),
        index.get("model_sha256"),
        index.get("mapping_sha256"),
    ) != (SCHEMA, MODEL_SHA256, MAPPING_SHA256):
        raise ValueError("wrong Danbooru model or class order")
    tags, aliases = index["tags"], index.get("aliases")
    if not isinstance(aliases, dict) or any(
        not valid_name(a) or a in tags or not isinstance(t, str) or t not in tags
        for a, t in aliases.items()
    ):
        raise ValueError("invalid or ambiguous artist alias")
    guard = index.get("print_guard")
    if guard is not None:
        from .data import CMA_MANIFESTS

        if (
            not isinstance(guard, dict)
            or guard.get("manifest_sha256") not in CMA_MANIFESTS
            or not re.fullmatch(r"[0-9a-f]{64}", str(guard.get("split_sha256", "")))
            or type(guard.get("threshold")) not in (float, int)
            or not 0 < guard["threshold"] <= 1
            or not isinstance(guard.get("vectors"), list)
        ):
            raise ValueError("unrecognized print reference")
        x = np.asarray(guard["vectors"], dtype=np.float64)
        if (
            x.ndim != 2
            or x.shape[1] != 300
            or not 2 <= len(x) <= 123
            or not np.isfinite(x).all()
            or np.any(x < 0)
            or not np.allclose(np.linalg.norm(x, axis=1), 1, atol=1e-6)
        ):
            raise ValueError("invalid print vectors")


def class_tags(index, labels):
    aliases, tags = index.get("aliases", {}), index["tags"]
    return [
        name if name in tags else None
        for name in (aliases.get(label, label) for label in labels)
    ]


def project(logits, count):
    """Average normalized probabilities, never logits or a truncated candidate list."""
    if logits.shape != (2, count) or not np.isfinite(logits).all():
        raise ValueError("expected two complete finite logit vectors")
    x = logits.astype(np.float64)
    p = np.exp(x - x.max(axis=1, keepdims=True))
    return (p / p.sum(axis=1, keepdims=True)).mean(axis=0)


class ArtistHead:
    def __init__(self, index, labels):
        self.index = index
        self.names = class_tags(index, labels)
        # A missing tag competes as its own class. It must not absorb other unknowns.
        groups = defaultdict(list)
        for i, name in enumerate(self.names):
            groups[i if name is None else name].append(i)
        self.groups = list(groups.values())
        self.dest = np.empty(len(labels), dtype=np.int64)
        for target, members in enumerate(self.groups):
            self.dest[members] = target

    def pool(self, scores):
        return np.bincount(self.dest, weights=scores, minlength=len(self.groups))

    def rank(self, scores, limit, min_score):
        if (
            type(limit) is not int
            or not 1 <= limit <= 25
            or not 0 <= min_score <= 1
            or scores.shape != self.dest.shape
            or not np.isfinite(scores).all()
            or (scores < 0).any()
            or not np.isclose(scores.sum(), 1)
        ):
            raise ValueError("invalid artist scores or ranking parameters")
        grouped = self.pool(scores)
        order = np.argsort(-grouped, kind="stable")
        if grouped[order[0]] < min_score or (
            len(order) > 1 and grouped[order[0]] - grouped[order[1]] <= 1e-7
        ):
            return "no_clear_match", []
        if self.names[self.groups[order[0]][0]] is None:
            return "unverified_top_tag", []
        rows = []
        for rank, g in enumerate(order[:limit], 1):
            members = self.groups[g]
            name = self.names[members[0]]
            if name is None or grouped[g] < min_score:
                continue
            row = {
                "tag": name,
                "rank": rank,
                "score": float(grouped[g]),
                "class_id": max(members, key=scores.__getitem__),
            }
            if len(members) > 1:
                row["class_ids"] = members
            rows.append(row)
        return None, rows


def fit_guard(corpus):
    """Train a one-class nearest-neighbour detector using only reviewed CC0 prints."""
    from .data import CMA_MANIFESTS
    from .images import read_image
    from .visual import describe

    if corpus.id not in CMA_MANIFESTS:
        raise ValueError("expected a reviewed CC0 print manifest")
    vectors = []
    for row in corpus.parts["train"]:
        rgb = read_image(corpus.root / row["file"], row["sha256"])[0]
        x = describe(rgb).vector.astype(np.float64)
        vectors.append(x / np.linalg.norm(x))
    x = np.round(np.asarray(vectors), 8)
    sims = x @ x.T
    np.fill_diagonal(sims, -np.inf)
    return {
        "manifest_sha256": corpus.id,
        "split_sha256": corpus.split_id,
        "vectors": x.tolist(),
        "threshold": float(np.quantile(sims.max(axis=1), 0.10)),
    }


def resembles_print(guard, vector):
    if guard is None:
        return False
    unit = vector / np.linalg.norm(vector)
    return bool(np.max(np.asarray(guard["vectors"]) @ unit) >= guard["threshold"])
