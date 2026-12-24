"""Local tag resolution. Post evidence and model hypotheses have separate semantics."""

import json
from datetime import date
from pathlib import Path
from urllib.parse import quote

from . import __version__
from .images import read_image
from .kaloscope import Kaloscope
from .visual import describe

HOST = "https://safebooru.donmai.us"
VERIFIED = json.loads(Path(__file__).with_name("safebooru.json").read_bytes())


def valid_name(name):
    return (
        0 < len(name) <= 255
        and name == name.lower()
        and name.isprintable()
        and not any(c.isspace() for c in name)
        and not name.startswith(("-", "~"))
        and not any(x in name for x in ("*", ":", "##"))
    )


def tag_url(name):
    return HOST + "/posts?tags=" + quote(name, safe="") + "+rating%3Ag"


def registry(path):
    index = json.loads(path.read_bytes())
    if not isinstance(index, dict) or index.get("source") != HOST + "/tags":
        raise ValueError("expected a Safebooru artist tag snapshot")
    if not isinstance(index.get("checked_utc"), str):
        raise TypeError("missing snapshot date")
    date.fromisoformat(index["checked_utc"])
    tags = index.get("tags")
    if not isinstance(tags, dict) or not tags:
        raise ValueError("empty artist tags")
    for name, tag_id in tags.items():
        if not valid_name(name) or type(tag_id) is not int or tag_id <= 0:
            raise ValueError(f"invalid artist tag {name!r}")
    if len(set(tags.values())) != len(tags):
        raise ValueError("duplicate tag ID")
    if tags.get(VERIFIED["tag"]) != VERIFIED["tag_id"]:
        raise ValueError("recheck pinned artist against Safebooru")
    return index


def candidate(tag, tags):
    return {"tag": tag, "tag_id": tags[tag], "url": tag_url(tag)}


def resolve_ranks(rows, tags):
    # Keep the rank in the original output. A missing winner cannot be replaced.
    if not rows:
        return "no_clear_match", []
    if rows[0]["tag"] not in tags:
        return "unverified_top_tag", []
    return None, [
        dict(
            candidate(r["tag"], tags), rank=i, score=r["score"], class_id=r["class_id"]
        )
        for i, r in enumerate(rows, 1)
        if r["tag"] in tags
    ]


def analyze(image: Path, index, models=None, limit=5, min_score=0.05):
    if type(limit) is not int or not 1 <= limit <= 25 or not 0 <= min_score <= 1:
        raise ValueError("invalid limit or score cutoff")
    rgb, digest = read_image(image)
    visual = describe(rgb).report
    tags = index["tags"]
    result = {
        "engine": __version__,
        "source": index["source"],
        "checked_utc": index["checked_utc"],
        "visual": visual,
        "status": "unknown",
        "reason": None,
        "candidates": [],
        "score_type": None,
    }
    if visual["low_information"]:
        result["reason"] = "low_information"
        return result
    for post in VERIFIED["posts"]:
        if digest == post["sha256"]:
            result.update(
                status="exact_post",
                candidates=[
                    dict(
                        candidate(VERIFIED["tag"], tags),
                        post_id=post["post_id"],
                        post_url=post["url"],
                    )
                ],
            )
            return result
    if models is None:
        result["reason"] = "model_required"
        return result
    model = Kaloscope(models)
    ranked = model.rank(rgb, limit, min_score)
    reason, choices = resolve_ranks(ranked, tags)
    result.update(
        status="unknown" if reason else "ranked",
        reason=reason,
        candidates=choices,
        score_type="softmax_not_authorship_probability",
        model="Kaloscope 2.0 ONNX",
        min_score=min_score,
        limit=limit,
    )
    return result
