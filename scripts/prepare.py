"""Import a reviewed CSV next to its images. Never grant rights automatically."""

import argparse
import csv
import json
from pathlib import Path

from lse import artist, safebooru
from lse.data import FIELDS, Corpus, require_rights, resolve
from lse.images import read_image
from lse.safebooru import registry


def prepare(ledger, tags=None, *, danbooru=False):
    index = (
        registry(tags, artist.HOST if danbooru else safebooru.HOST) if tags else None
    )
    root = ledger.resolve().parent
    rows = []
    with ledger.open(encoding="utf-8-sig", newline="") as stream:
        for raw in csv.DictReader(stream):
            row = {k: raw[k].strip() for k in (*FIELDS, "role")}
            row["training_allowed"] = raw["training_allowed"] == "true"
            if "train_only" in raw:
                if raw["train_only"] not in ("true", "false", ""):
                    raise ValueError("invalid train_only column")
                row["train_only"] = raw["train_only"] == "true"
            require_rights(row)
            if index:
                if danbooru:
                    row["label"] = index["aliases"].get(row["label"], row["label"])
                    if row["label"] not in index["tags"]:
                        raise ValueError(
                            "expected verified Danbooru artist tag in label"
                        )
                if row["label"] not in index["tags"]:
                    raise ValueError("expected exact Safebooru artist tag in label")
                row["tag_id"] = index["tags"][row["label"]]
            read_image(resolve(root, row["file"]), row["sha256"])
            rows.append(row)
    doc = {"domain": "artist", "images": rows}
    if index:
        doc["artist_tags"] = {k: index[k] for k in ("source", "checked_utc")}
    manifest = root / "manifest.json"
    with manifest.open("x", encoding="utf-8") as out:
        json.dump(doc, out, ensure_ascii=False, indent=2)
    try:
        corpus = Corpus(manifest)
    except Exception:
        manifest.unlink()
        raise
    with (root / "splits.json").open("x", encoding="utf-8") as out:
        json.dump(
            {
                key: [r["sha256"] for r in examples]
                for key, examples in corpus.parts.items()
            },
            out,
            indent=2,
        )
    return corpus.summary()


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("ledger", type=Path)
    group = cli.add_mutually_exclusive_group()
    group.add_argument("--danbooru-tags", type=Path)
    group.add_argument(
        "--safebooru-tags",
        type=Path,
        help="require exact Safebooru artist labels in this reviewed CSV",
    )
    args = cli.parse_args()
    print(
        json.dumps(
            prepare(
                args.ledger,
                args.safebooru_tags or args.danbooru_tags,
                danbooru=bool(args.danbooru_tags),
            ),
            indent=2,
        )
    )
