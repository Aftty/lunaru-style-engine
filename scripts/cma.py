"""Rebuild the reviewed Cleveland Museum of Art print dataset from its pinned ledger."""

import json
import re
import sys
from hashlib import sha256
from pathlib import Path
from urllib.request import urlopen

from lse.data import Corpus
from lse.images import LIMIT


def build(root, cache=None):
    root.mkdir(parents=True, exist_ok=False)
    ledger = Path(__file__).resolve().parents[1] / "docs" / "cma-cc0.json"
    doc = json.loads(ledger.read_text(encoding="utf-8"))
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
            data = (cache / row["file"]).read_bytes()
        if len(data) > LIMIT or sha256(data).hexdigest() != row["sha256"]:
            raise ValueError(f"review updated image and rights for {accession}")
        (root / row["file"]).write_bytes(data)
    manifest = root / "manifest.json"
    manifest.write_bytes(ledger.read_bytes())
    return Corpus(manifest).summary()


if __name__ == "__main__":
    print(
        json.dumps(
            build(Path(sys.argv[1]), Path(sys.argv[2]) if len(sys.argv) > 2 else None),
            indent=2,
        )
    )
