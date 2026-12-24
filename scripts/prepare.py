"""Import a reviewed CSV next to its images. Never grant rights automatically."""

import csv
import json
import sys
from pathlib import Path

from lse.data import FIELDS, Corpus, require_rights, resolve
from lse.images import read_image


def prepare(ledger):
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
            read_image(resolve(root, row["file"]), row["sha256"])
            rows.append(row)
    doc = {"domain": "artist", "images": rows}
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
    print(json.dumps(prepare(Path(sys.argv[1])), indent=2))
