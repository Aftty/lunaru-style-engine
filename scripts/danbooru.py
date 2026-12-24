"""Fetch only reviewed Commons originals linked to general-rated Danbooru posts."""

import argparse
import json
import time
from hashlib import md5, sha256
from pathlib import Path
from urllib.request import Request, urlopen

from lse.data import CMA_MANIFESTS, Corpus, require_rights, resolve
from lse.images import LIMIT, read_image

LEDGER = Path(__file__).resolve().parents[1] / "docs" / "danbooru-commons.json"
REVIEW = "92b68f3bae19aafd62b7999f0e652a96cd0bb5d7a6b19d8b4b6160f5b17791b2"
USER_AGENT = "LunaruStyleEngine/2.0 (https://github.com/Aftty/lunaru-style-engine)"


def reviewed():
    raw = LEDGER.read_bytes().replace(b"\r\n", b"\n")
    if sha256(raw).hexdigest() != REVIEW:
        raise ValueError("ledger changed; repeat per-file rights review")
    rows = json.loads(raw)
    for row in rows:
        require_rights(row)
        if (
            row["rating"] != "g"
            or row["license"] != "CC-BY-SA-3.0"
            or row["file"] != f"{row['post_id']}.png"
            or not row["url"].startswith(
                "https://upload.wikimedia.org/wikipedia/commons/"
            )
        ):
            raise ValueError("unexpected Commons record")
    return rows


def retrieve(row, cache):
    if cache is None:
        time.sleep(1.1)
        request = Request(row["url"], headers={"User-Agent": USER_AGENT})
        with urlopen(request, timeout=30) as response:
            data = response.read(LIMIT + 1)
    else:
        with resolve(cache.resolve(), row["file"]).open("rb") as source:
            data = source.read(LIMIT + 1)
    # SHA-256 pins the approved bytes. MD5 is only a cross-reference to the post.
    if (
        len(data) > LIMIT
        or sha256(data).hexdigest() != row["sha256"]
        or md5(data, usedforsecurity=False).hexdigest() != row["original_md5"]
    ):
        raise ValueError(f"recheck source and rights for post {row['post_id']}")
    return data


def build(root, cache=None, base=None):
    rows = reviewed()
    root.mkdir(parents=True, exist_ok=False)
    for row in rows:
        path = root / row["file"]
        path.write_bytes(retrieve(row, cache))
        read_image(path, row["sha256"])
    receipt = root / "credits.json"
    receipt.write_text(
        json.dumps(rows, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    result = {
        "review_sha256": REVIEW,
        "matched": len(rows),
        "artists": sorted({r["label"] for r in rows}),
    }
    if base is None:
        return result
    # One contemporary artist cannot form a classifier alone. Append after the
    # original split order so the six other artists keep their evaluation sets.
    raw = base.read_bytes()
    if sha256(raw).hexdigest() not in CMA_MANIFESTS:
        raise ValueError("expected a reviewed CMA manifest")
    original = Corpus(base)
    doc = json.loads(raw)
    for r in doc["images"]:
        data = resolve(original.root, r["file"]).read_bytes()
        (root / r["file"]).write_bytes(data)
    doc["split_order"] = original.labels + result["artists"]
    doc["images"].extend(rows)
    manifest = root / "manifest.json"
    manifest.write_text(
        json.dumps(doc, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    corpus = Corpus(manifest)
    for key in original.parts:
        kept = [r for r in corpus.parts[key] if "post_id" not in r]
        if kept != original.parts[key]:
            raise ValueError("original partitions changed")
    result["post_ids"] = {
        k: [r["post_id"] for r in part if "post_id" in r]
        for k, part in corpus.parts.items()
    }
    return {**result, **corpus.summary()}


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("root", type=Path)
    cli.add_argument(
        "--cache", type=Path, help="offline directory of reviewed PNGs named by post ID"
    )
    cli.add_argument(
        "--base",
        type=Path,
        help="also build a private seven-class pilot using this CMA manifest",
    )
    args = cli.parse_args()
    print(json.dumps(build(args.root, args.cache, args.base), indent=2))
