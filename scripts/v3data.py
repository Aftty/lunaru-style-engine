"""Reconstruct the pinned CC0 collection. Never grant rights to a new record."""

import argparse
import json
import re
import time
from hashlib import sha256
from pathlib import Path
from urllib.request import Request, urlopen

from lse.data import Corpus, resolve
from lse.images import LIMIT

LEDGER = Path(__file__).resolve().parents[1] / "docs" / "v3data.json"
PIN = "2960b9ab8a6cc06f146c0448a3763b5c44d28c6b27058abb222a886c54bb3a2a"
CMA = "https://openaccess-cdn.clevelandart.org"
AGENT = "LunaruStyleEngine/3.0 (https://github.com/Aftty/lunaru-style-engine)"


def verify(row):
    number = row["accession"]
    if (
        not re.fullmatch(r"[0-9]+\.[0-9]+", number)
        or row["file"] != number + ".jpg"
        or row["source"] != f"https://clevelandart.org/art/{number}"
        or row["license"] != "CC0-1.0"
        or row["training_allowed"] is not True
        or not 0 < row["death_year"] < 1900
        or row["medium"] not in {"Print", "Drawing", "Painting"}
        or not re.fullmatch(r"[a-f0-9]{64}", row["sha256"])
        or not row["evidence"].startswith(
            f"CMA object {row['object_id']} share_license_status=CC0,"
        )
    ):
        raise ValueError("unverified CMA object")
    return f"{CMA}/{number}/{number}_web.jpg"


def build(root, cache=None):
    raw = LEDGER.read_bytes().replace(b"\r\n", b"\n")
    if sha256(raw).hexdigest() != PIN:
        raise ValueError("the V3 ledger changed, repeat rights review")
    records = json.loads(raw)["images"]
    root.mkdir(parents=True, exist_ok=True)
    manifest = root / "manifest.json"
    if manifest.exists():
        raise FileExistsError(manifest)
    # Pinned partial downloads are reusable across interrupted runs.
    for row in records:
        url = verify(row)
        target = root / row["file"]
        if target.exists() or cache:
            folder = root if target.exists() else cache
            with resolve(folder.resolve(), row["file"]).open("rb") as stream:
                data = stream.read(LIMIT + 1)
        else:
            time.sleep(0.22)
            with urlopen(
                Request(url, headers={"User-Agent": AGENT}), timeout=30
            ) as stream:
                if stream.url != url:
                    raise ValueError("unexpected CMA redirect")
                data = stream.read(LIMIT + 1)
        if len(data) > LIMIT or sha256(data).hexdigest() != row["sha256"]:
            raise ValueError(f"image changed, review rights for {row['accession']}")
        if not target.exists():
            with target.open("xb") as out:
                out.write(data)
    with manifest.open("xb") as out:
        out.write(raw)
    return Corpus(manifest).summary()


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("root", type=Path)
    cli.add_argument("--cache", type=Path)
    print(json.dumps(build(**vars(cli.parse_args())), indent=2))
