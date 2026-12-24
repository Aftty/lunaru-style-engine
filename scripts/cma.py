"""Rebuild the reviewed Cleveland Museum of Art print dataset from its pinned ledger."""

import argparse
import json
import re
from hashlib import sha256
from pathlib import Path
from urllib.request import urlopen

from lse.data import CMA_MANIFESTS, Corpus, resolve
from lse.images import LIMIT


def build(root, cache=None, *, extended=False):
    root.mkdir(parents=True, exist_ok=False)
    ledger = Path(__file__).resolve().parents[1] / "docs" / "cma-cc0.json"
    raw = ledger.read_bytes().replace(b"\r\n", b"\n")
    doc = json.loads(raw)
    if extended:
        extra = json.loads(ledger.with_name("cma-extra.json").read_bytes())
        if not all(r["train_only"] is True for r in extra):
            raise ValueError("unlocked CMA supplement")
        doc["images"].extend(extra)
        raw = (json.dumps(doc, indent=2, ensure_ascii=False) + "\n").encode()
    if sha256(raw).hexdigest() not in CMA_MANIFESTS:
        raise ValueError("CMA ledger changed, repeat rights review")
    for row in doc["images"]:
        accession = row["accession"]
        if (
            not re.fullmatch(r"[0-9]+\.[0-9]+", accession)
            or row["file"] != accession + ".jpg"
            or row["license"] != "CC0-1.0"
            or row["training_allowed"] is not True
        ):
            raise ValueError("unexpected CMA record")
        if cache is None:
            url = f"https://openaccess-cdn.clevelandart.org/{accession}/{accession}_web.jpg"
            with urlopen(url, timeout=30) as response:
                data = response.read(LIMIT + 1)
        else:
            with resolve(cache.resolve(), row["file"]).open("rb") as stream:
                data = stream.read(LIMIT + 1)
        if len(data) > LIMIT or sha256(data).hexdigest() != row["sha256"]:
            raise ValueError(f"review updated image and rights for {accession}")
        (root / row["file"]).write_bytes(data)
    manifest = root / "manifest.json"
    manifest.write_bytes(raw)
    return Corpus(manifest).summary()


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("root", type=Path)
    cli.add_argument("cache", type=Path, nargs="?")
    cli.add_argument(
        "--extended", action="store_true", help="add reviewed train-only records"
    )
    args = cli.parse_args()
    print(json.dumps(build(args.root, args.cache, extended=args.extended), indent=2))
