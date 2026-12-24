"""Self-contained Safebooru-tagged illustration model. No external inference."""

import json
from hashlib import sha256
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import numpy as np

from .data import Corpus
from .safebooru import HOST, candidate, valid_name
from .vision import Vision, grid, regions, tags, validate
from .visual import describe

SCHEMA = "lse.illustration.4"
LICENSE = "https://creativecommons.org/licenses/by-sa/4.0/"


def fingerprint(data):
    body = {k: v for k, v in data.items() if k not in {"onnx", "fingerprint", "sha256"}}
    return sha256(
        json.dumps(
            body, sort_keys=True, allow_nan=False, separators=(",", ":")
        ).encode()
    ).hexdigest()


def label_map(records):
    mapping = {}
    for r in records:
        name = r["tag"]
        params = parse_qs(urlsplit(r["source"]).query)
        if (
            r["category"] != 1
            or not valid_name(name)
            or type(r["tag_id"]) is not int
            or r["tag_id"] <= 0
            or not r["source"].startswith(HOST + "/tags?")
            or params.get("search[name]") != [name]
            or params.get("search[category]") != ["1"]
            or len(r["sha256"]) != 64
            or name in mapping
        ):
            raise ValueError("unverified Safebooru artist")
        mapping[name] = r["tag_id"]
    if len(set(mapping.values())) != len(mapping):
        raise ValueError("conflicting Safebooru artist IDs")
    return mapping


def verified_post(row):
    link = row.get("safebooru", {})
    return (
        link.get("rating") == "g"
        and link.get("status") == "active"
        and link.get("match_type") in ("file_md5", "composition_only")
        and link.get("source") == HOST + "/posts/" + str(link.get("post_id"))
        and type(link.get("post_id")) is int
        and link["post_id"] > 0
        and link.get("tag") == row["label"]
        and link.get("tag_id") == row.get("tag_id")
        and len(link.get("sha256", "")) == 64
        and link.get("image_sha256") == row["sha256"]
    )


class Illustrations(Corpus):
    """Require separate evidence for image rights and tag identity."""

    evaluation_roles = frozenset({"unknown_val", "unknown_test"})

    def __init__(self, manifest: Path):
        raw = manifest.read_bytes()
        doc = json.loads(raw)
        ids = label_map(doc["artists"])
        if doc["domain"] != "artist" or doc.get("source") != HOST + "/tags":
            raise ValueError("expected Safebooru illustration ledger")
        owners = {}
        posts = set()
        for row in doc["images"]:
            if (
                row.get("kind") != "illustration"
                or not row.get("author")
                or not row.get("license_url", "").startswith("https://")
                or not row["source"].startswith("https://")
                or row.get("use") not in ("fit", "unknown_val", "unknown_test")
                or row.get("role")
                != {
                    "fit": "known",
                    "unknown_val": "unknown_val",
                    "unknown_test": "unknown_test",
                }[row["use"]]
                or row.get("train_only")
                or owners.setdefault(row["author"].casefold(), row["label"])
                != row["label"]
            ):
                raise ValueError("invalid illustration approval or artist role")
            if row["role"] == "known" and (
                not verified_post(row)
                or not row["license_url"].startswith("https://creativecommons.org/")
                or row["label"] not in ids
                or ids[row["label"]] != row.get("tag_id")
                or row.get("distribute_model") is not True
                or row["license"]
                not in {
                    "CC-BY-SA-4.0",
                    "CC-BY-SA-3.0",
                    "CC-BY-4.0",
                    "CC-BY-3.0",
                    "CC0-1.0",
                }
            ):
                raise ValueError("missing artist tag or redistribution approval")
            if row["role"] == "known":
                post_id = row["safebooru"]["post_id"]
                if post_id in posts:
                    raise ValueError("duplicate post")
                posts.add(post_id)
        super().__init__(manifest)
        if (
            min(
                sum(r["label"] == name for r in self.parts["train"])
                for name in self.labels
            )
            < 2
        ):
            raise ValueError("need at least two independent training works per artist")
        if self.id != sha256(raw).hexdigest() or set(ids) != set(self.labels):
            raise ValueError("unmatched tag or changed ledger")
        self.artists = doc["artists"]
        self.ids = ids


def check(info):
    if (
        info.get("schema") != SCHEMA
        or info.get("source") != HOST + "/tags"
        or info.get("license") != LICENSE
        or "controls" in info
    ):
        raise ValueError("expected a v4 Safebooru model")
    raw = validate(info, schema=SCHEMA)
    if len(info["thresholds"]) != len(info["labels"]) or not all(
        type(v) in (int, float) and np.isfinite(v) for v in info["thresholds"]
    ):
        raise ValueError("invalid artist thresholds")
    mapping = label_map(info["artists"])
    if (
        set(info["labels"]) != set(mapping)
        or not all(
            w.get("tag_id") == mapping[w["artist"]]
            and w.get("source", "").startswith("https://")
            and w.get("post", "").startswith(HOST + "/posts/")
            for w in info["works"]
        )
        or fingerprint(info) != info["fingerprint"]
    ):
        raise ValueError("inconsistent model labels or provenance")
    return raw


def decisions(scores, sims, ref, cut):
    """Reject ambiguous winners and unsupported predictions; no softmax."""
    ix = np.argsort(-scores, axis=1, kind="stable")
    best = np.take_along_axis(scores, ix[:, :2], axis=1)
    near = sims.argmax(1)
    margin = best[:, 0] - best[:, 1]
    metric = sims.max(1) + 0.5 * margin
    supported = (ref[near] == ix[:, 0]) & (margin > 1e-6) & (best[:, 0] > 0)
    limits = np.broadcast_to(cut, (scores.shape[1],))
    return ix, metric, supported & (metric >= limits[ix[:, 0]])


class SafeVision(Vision):
    def __init__(self, path):
        import onnxruntime as ort

        self.info = json.loads(Path(path).read_bytes())
        opts = ort.SessionOptions()
        opts.intra_op_num_threads = 2
        self.session = ort.InferenceSession(
            check(self.info), sess_options=opts, providers=["CPUExecutionProvider"]
        )
        metadata = self.session.get_modelmeta().custom_metadata_map
        if metadata.get("lse.fingerprint") != self.info["fingerprint"]:
            raise ValueError("model and label fingerprints differ")
        sizes = [
            ("embedding", self.info["dimensions"]),
            ("scores", len(self.info["labels"])),
            ("similarities", len(self.info["works"])),
        ]
        if [(o.name, o.shape[-1]) for o in self.session.get_outputs()] != sizes:
            raise ValueError("incompatible output dimensions")
        self.ids = label_map(self.info["artists"])
        self.ref = np.array(
            [self.info["labels"].index(r["artist"]) for r in self.info["works"]]
        )

    def analyze_rgb(self, rgb, digest):
        f = describe(rgb)
        v = f.report
        result = {
            "engine": self.info["version"],
            "model": "Lunaru Vision 4",
            "source": HOST + "/tags",
            "model_sha256": self.info["sha256"],
            "visual": v,
            "tags": tags(v),
            "regions": {},
            "status": "unknown",
            "score_type": "ranking_only",
            "candidates": [],
            "related": [],
            "registered": len(self.ids),
        }
        if v["low_information"]:
            return dict(result, reason="low_information")
        pixels = grid(rgb)
        result["regions"] = regions(pixels)
        _, scores, sims = self.predict(
            {
                "rgb": pixels[None].astype("float32"),
                "histogram": f.vector[None].astype("float32"),
            }
        )
        order, metric, keep = decisions(
            scores[None], sims[None], self.ref, self.info["thresholds"]
        )
        result.update(
            confidence_metric=float(metric[0]),
            threshold=self.info["thresholds"][order[0, 0]],
        )
        if keep[0]:
            result.update(
                status="ranked",
                candidates=[
                    dict(
                        candidate(self.info["labels"][i], self.ids),
                        score=float(scores[i]),
                        rank=k + 1,
                    )
                    for k, i in enumerate(order[0, :5])
                    if scores[i] > 0
                ],
            )
        else:
            result["reason"] = "outside_reference"
        rows = self.info["works"]
        result["training_file"] = any(row["id"] == digest for row in rows)
        result["related"] = [
            dict(rows[i], similarity=float(sims[i]))
            for i in np.argsort(-sims, kind="stable")[:6]
            if rows[i]["id"] != digest
        ][:5]
        return result
