"""Local tag resolution. Post evidence and model hypotheses have separate semantics."""

import json
from datetime import date
from pathlib import Path
from urllib.parse import quote

from . import __version__, artist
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


def tag_url(name, host=HOST):
    return host + "/posts?tags=" + quote(name, safe="") + "+rating%3Ag"


def registry(path, host=HOST):
    index = json.loads(path.read_bytes())
    if (
        host not in (artist.HOST, HOST)
        or not isinstance(index, dict)
        or index.get("source") != host + "/tags"
    ):
        raise ValueError(f"expected artist tag snapshot from {host}")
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
        raise ValueError("recheck pinned artist against source")
    if host == artist.HOST:
        artist.validate(index, valid_name)
    elif "aliases" in index or "print_guard" in index:
        raise ValueError("unexpected Danbooru data in Safebooru snapshot")
    return index


def candidate(tag, tags, host=HOST):
    return {"tag": tag, "tag_id": tags[tag], "url": tag_url(tag, host)}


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


def analyze(
    image: Path, index, models=None, limit=5, min_score=0.05, *, agreement_only=False
):
    if type(limit) is not int or not 1 <= limit <= 25 or not 0 <= min_score <= 1:
        raise ValueError("invalid limit or score cutoff")
    rgb, digest = read_image(image)
    features = describe(rgb)
    visual = features.report
    dan = index["source"] == artist.SOURCE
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
                        candidate(VERIFIED["tag"], tags, artist.HOST if dan else HOST),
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
    if dan:
        result["views"] = 2
        logits = model.predict_views(rgb)
        if logits is None:
            reason, choices = "no_clear_match", []
        elif artist.resembles_print(index.get("print_guard"), features.vector):
            reason, choices = "print_reference", []
        else:
            head = artist.ArtistHead(index, model.labels)
            reason, rows = head.rank(
                artist.project(logits, len(model.labels)), limit, min_score
            )
            choices = [{**candidate(r["tag"], tags, artist.HOST), **r} for r in rows]
            if choices:
                per_view = {}
                for i, key in enumerate(("center", "full")):
                    _, first = head.rank(
                        artist.project(logits[[i, i]], len(model.labels)), 1, 0
                    )
                    if agreement_only and (
                        not first or first[0]["tag"] != choices[0]["tag"]
                    ):
                        reason, choices = "view_disagreement", []
                        break
                    per_view[key] = (
                        {**candidate(first[0]["tag"], tags, artist.HOST), **first[0]}
                        if first and first[0]["score"] >= min_score
                        else None
                    )
                if choices:
                    result["view_candidates"] = per_view
        result["agreement_only"] = agreement_only
        if hasattr(model, "storage"):
            result["runtime"] = {"precision": model.storage, "provider": "cpu"}
    else:
        ranked = model.rank(rgb, limit, min_score)
        reason, choices = resolve_ranks(ranked, tags)
    result.update(
        status="unknown" if reason else "ranked",
        reason=reason,
        candidates=choices,
        score_type=artist.SCORE if dan else "softmax_not_authorship_probability",
        model="Kaloscope 2.0 ONNX",
        min_score=min_score,
        limit=limit,
    )
    return result
