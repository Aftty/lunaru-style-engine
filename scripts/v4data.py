"""Rebuild the reviewed illustration-only dataset. Never crawl arbitrary posts."""

import argparse
import json
import time
from hashlib import sha256
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

from lse.images import LIMIT, decode_image
from lse.safevision import Illustrations

LEDGER = Path(__file__).resolve().parents[1] / "docs/v4data.json"
PIN = "2d261c6ab136070a551c507758ca65090830b22aea0319b67152e83e29036915"
HOSTS = {
    "upload.wikimedia.org",
    "thumb.wikimedia.org",
    "krita.org",
    "cdn.kde.org",
    "tysontan.com",
    "cdn.prod.website-files.com",
    "raw.githubusercontent.com",
}


def rows():
    data = LEDGER.read_bytes().replace(b"\r\n", b"\n")
    if sha256(data).hexdigest() != PIN:
        raise ValueError("recheck dataset rights before changing the ledger")
    doc = json.loads(data)
    all_rows = doc["images"] + doc["transfer_test"]
    if len({r["sha256"] for r in all_rows}) != len(all_rows):
        raise ValueError("duplicate file")
    for row in all_rows:
        url = urlsplit(row["url"])
        if (
            url.scheme != "https"
            or url.netloc not in HOSTS
            or Path(row["file"]).name != row["file"]
        ):
            raise ValueError("unexpected source or filename")
    return data, all_rows


def build(root, cache=None):
    data, records = rows()
    root.mkdir(parents=True, exist_ok=True)
    output = root / "manifest.json"
    if output.exists():
        raise FileExistsError(output)
    for row in records:
        target = root / row["file"]
        if target.exists() or cache:
            disk = target if target.exists() else cache / row["file"]
            if disk.is_symlink():
                raise ValueError("unexpected symlink")
            with disk.open("rb") as stream:
                raw = stream.read(LIMIT + 1)
        else:
            time.sleep(1.25)
            req = Request(
                row["url"],
                headers={
                    "User-Agent": "LunaruStyleEngine/4.0 (https://github.com/Aftty/lunaru-style-engine)"
                },
            )
            with urlopen(req, timeout=40) as response:
                raw = response.read(LIMIT + 1)
        decode_image(raw, row["sha256"])
        if not target.exists():
            with target.open("xb") as stream:
                stream.write(raw)
    with output.open("xb") as stream:
        stream.write(data)
    result = Illustrations(output).summary()
    return {**result, "checked": len(records)}


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("root", type=Path)
    p.add_argument("--cache", type=Path)
    print(json.dumps(build(**vars(p.parse_args())), indent=2))
