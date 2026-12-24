"""LSE Vision 3. A small multi-scale convolutional retrieval and attribution model."""

import base64
import json
import math
from hashlib import sha256
from pathlib import Path

import numpy as np

from .gallery import unit
from .images import read_image
from .visual import describe

SIDE = 64
SCHEMA = "lse.vision.3"
REGIONS = {
    "top": (0, 0, 64, 24),
    "middle": (0, 20, 64, 44),
    "bottom": (0, 40, 64, 64),
    "center": (16, 16, 48, 48),
}


def grid(rgb):
    """Four-by-four subpixel samples per cell, identical integer math in JS."""
    w, h = rgb.size
    if min(w, h) < 8:
        raise ValueError("image too small for Vision")
    a = np.asarray(rgb)
    ticks = np.arange(4 * SIDE) * 2 + 1
    pixels = a[(ticks * h // (8 * SIDE))[:, None], ticks * w // (8 * SIDE)]
    return (
        (pixels.reshape(SIDE, 4, SIDE, 4, 3).sum(axis=(1, 3), dtype=np.int32) + 8) // 16
    ).astype("uint8")


def regions(pixels):
    from PIL import Image

    return {
        key: {
            k: v
            for k, v in describe(Image.fromarray(pixels[y:b, x:r])).report.items()
            if k
            in {
                "luma",
                "saturation",
                "edge_density",
                "contrast",
                "flat_area",
                "dark_ridges",
            }
        }
        for key, (x, y, r, b) in REGIONS.items()
    }


def tags(v):
    """Opt-in descriptive prompt vocabulary; not object or character recognition."""
    if v["low_information"]:
        return []
    out = []
    for yes, term in [
        (v["saturation"] < 0.055, "monochrome"),
        (v["saturation"] > 0.52, "vibrant_colors"),
        (0.055 <= v["saturation"] < 0.22, "muted_colors"),
        (v["luma"] > 0.70, "high_key"),
        (v["luma"] < 0.30, "low_key"),
        (v["contrast"] >= 0.24, "high_contrast"),
        (v["flat_area"] > 0.62, "flat_color"),
        (v["dark_ridges"] > 0.10, "lineart"),
        (v["warmth"] > 0.09, "warm_colors"),
        (v["warmth"] < -0.09, "cool_colors"),
    ]:
        if yes:
            out.append(term)
    return out


def inputs(rgb):
    pixels = grid(rgb)
    f = describe(rgb)
    return {
        "rgb": pixels[None].astype("float32"),
        "histogram": f.vector[None].astype("float32"),
    }, f.report


def supported(winner, neighbors):
    """The closest work and an absolute majority must agree on the artist."""
    return (
        bool(neighbors)
        and neighbors[0] == winner
        and neighbors.count(winner) > len(neighbors) // 2
    )


def controls(info):
    record = info.get("controls")
    if record is None:
        return None
    raw = base64.b64decode(record["vectors"], validate=True)
    if (
        not record["count"]
        or len(raw) != record["count"] * info["dimensions"] * 4
        or sha256(raw).hexdigest() != record["sha256"]
    ):
        raise ValueError("invalid negative controls")
    vectors = np.frombuffer(raw, dtype="<f4").reshape(
        record["count"], info["dimensions"]
    )
    if not np.isfinite(vectors).all() or not np.allclose(
        np.linalg.norm(vectors, axis=1), 1, atol=1e-4
    ):
        raise ValueError("invalid control embeddings")
    return vectors


def validate(info, *, schema=SCHEMA):
    if (
        not isinstance(info, dict)
        or info.get("schema") != schema
        or not isinstance(info.get("threshold"), (float, int))
        or not math.isfinite(info["threshold"])
        or not isinstance(info.get("labels"), list)
        or len(info["labels"]) < 2
        or not all(isinstance(x, str) and x.strip() for x in info["labels"])
        or len(set(info["labels"])) != len(info["labels"])
        or not isinstance(info.get("works"), list)
        or not info["works"]
        or not isinstance(info.get("onnx"), str)
        or not isinstance(info.get("sha256"), str)
        or not isinstance(info.get("dimensions"), int)
    ):
        raise ValueError("invalid Vision bundle")
    names = set(info["labels"])
    if not all(
        isinstance(row, dict)
        and row.get("artist") in names
        and isinstance(row.get("id"), str)
        for row in info["works"]
    ):
        raise ValueError("invalid work metadata")
    raw = base64.b64decode(info["onnx"], validate=True)
    if sha256(raw).hexdigest() != info["sha256"]:
        raise ValueError("Vision ONNX digest mismatch")
    return raw


class Vision:
    def __init__(self, path: Path):
        import onnxruntime as ort

        self.info = json.loads(path.read_bytes())
        opts = ort.SessionOptions()
        opts.intra_op_num_threads = 2
        self.session = ort.InferenceSession(
            validate(self.info), sess_options=opts, providers=["CPUExecutionProvider"]
        )

        self.controls = controls(self.info)
        expected = [
            ("embedding", self.info["dimensions"]),
            ("scores", len(self.info["labels"])),
            ("similarities", len(self.info["works"])),
        ]
        if [(o.name, o.shape[-1]) for o in self.session.get_outputs()] != expected:
            raise ValueError("Vision dimensions differ from model metadata")

    def infer(self, rgb):
        feed, v = inputs(rgb)
        if v["low_information"]:
            raise ValueError("low information image")
        return self.predict(feed)

    def predict(self, feed):
        z, scores, similarities = self.session.run(None, feed)
        if not all(np.isfinite(a).all() for a in (z, scores, similarities)):
            raise ValueError("invalid inference output")
        return z[0], scores[0], similarities[0]

    def analyze(self, path: Path):
        return self.analyze_rgb(*read_image(path))

    def analyze_rgb(self, rgb, digest):
        features = describe(rgb)
        v = features.report
        result = {
            "engine": self.info["version"],
            "model": "LSE Vision 3",
            "visual": v,
            "tags": tags(v),
            "regions": {},
            "status": "unknown",
            "candidates": [],
            "related": [],
        }
        if v["low_information"]:
            result["reason"] = "low_information"
            return result
        pixels = grid(rgb)
        result["regions"] = regions(pixels)
        z, s, d = self.predict(
            {
                "rgb": pixels[None].astype("float32"),
                "histogram": features.vector[None].astype("float32"),
            }
        )
        order = np.argsort(-s, kind="stable")
        top, second = s[order[:2]]
        conf = float(top - 0.5 * second + d.max())
        result["confidence_metric"] = conf
        result["threshold"] = self.info["threshold"]
        result["score_type"] = "ranking_only"
        works = self.info["works"]
        nearest = np.argsort(-d, kind="stable")
        votes = [works[i]["artist"] for i in nearest[:5]]
        if self.controls is not None:
            result["nearest_control"] = float(np.max(self.controls @ z))
        if (
            d[nearest[0]] > result.get("nearest_control", -2) + 1e-6
            and top > 0
            and top - second > 1e-7
            and conf >= self.info["threshold"]
            and supported(self.info["labels"][order[0]], votes)
        ):
            result.update(
                status="ranked",
                candidates=[
                    {"artist": self.info["labels"][i], "score": float(s[i])}
                    for i in order[:5]
                ],
            )
        else:
            result["reason"] = "outside_reference"
        result["related"] = [
            {**works[i], "similarity": float(d[i])}
            for i in nearest[:6]
            if works[i]["id"] != digest
        ][:5]
        return result


def register(vision, corpus, output):
    """Enrol approved train rows without changing the frozen backbone or its labels."""
    bank = {}
    for row in corpus.parts["train"]:
        rgb = read_image(corpus.root / row["file"], row["sha256"])[0]
        bank.setdefault(row["label"], []).append(vision.infer(rgb)[0])
    profiles = {
        label: unit(np.mean(rows, axis=0)).tolist() for label, rows in bank.items()
    }
    doc = {
        "sha256": vision.info["sha256"],
        "manifest": corpus.id,
        "split": corpus.split_id,
        "profiles": profiles,
    }
    with output.open("x") as stream:
        json.dump(doc, stream, allow_nan=False)
    return {"registered": len(profiles)}


def retrieve(vision, profile, image):
    doc = json.loads(profile.read_bytes())
    if doc["sha256"] != vision.info["sha256"]:
        raise ValueError("profiles belong to another model")
    z = vision.infer(read_image(image)[0])[0]
    records = []
    for name, center in doc["profiles"].items():
        a = np.asarray(center, dtype=np.float32)
        if (
            a.shape != z.shape
            or not np.isfinite(a).all()
            or not np.isclose(np.linalg.norm(a), 1.0, atol=1e-4)
        ):
            raise ValueError("invalid profile embedding")
        records.append({"artist": name, "cosine": float(np.clip(z @ a, -1, 1))})
    return {"similar_only": sorted(records, key=lambda row: -row["cosine"])[:5]}
