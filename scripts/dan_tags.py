"""Build a Kaloscope artist adapter from public metadata and approved reference prints."""

import argparse
import json
import time
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

from lse import artist
from lse.data import Corpus
from lse.kaloscope import MAPPING_SHA256, MODEL_SHA256, load_labels
from lse.safebooru import VERIFIED, valid_name

LEDGER = Path(__file__).resolve().parents[1] / "docs/danbooru-sources.json"
AGENT = "LunaruStyleEngine/2.0 (https://github.com/Aftty/lunaru-style-engine)"
MAX_PAGE = 2 * 1024 * 1024


def page(cache, name, record, refresh):
    path = cache / name
    if not path.resolve().is_relative_to(cache.resolve()):
        raise ValueError("unexpected cache path")
    if refresh:
        url = record["url"]
        address = urlsplit(url)
        if (
            address.scheme != "https"
            or address.netloc != "danbooru.donmai.us"
            or address.path not in ("/tags.json", "/tag_aliases.json")
        ):
            raise ValueError("expected Danbooru metadata API")
        time.sleep(1.1)
        with urlopen(Request(url, headers={"User-Agent": AGENT}), timeout=35) as stream:
            if (
                stream.url != url
                or stream.headers.get_content_type() != "application/json"
            ):
                raise ValueError("unexpected metadata response")
            data = stream.read(MAX_PAGE + 1)
    else:
        with path.open("rb") as stream:
            data = stream.read(MAX_PAGE + 1)
        if sha256(data).hexdigest() != record["sha256"]:
            raise ValueError(f"changed cached response {name}")
    if len(data) > MAX_PAGE:
        raise ValueError("oversized metadata response")
    rows = json.loads(data)
    if not isinstance(rows, list) or len(rows) > 1000:
        raise ValueError("expected one page of metadata")
    if refresh:
        with path.open("xb") as stream:
            stream.write(data)
        record["sha256"] = sha256(data).hexdigest()
    return rows


def collect(pages):
    tags, links = {}, {}
    for kind, rows in pages:
        for r in rows:
            if kind == "tags":
                if (
                    type(r["category"]) is not int
                    or r["category"] != 1
                    or r["is_deprecated"] is not False
                    or type(r["post_count"]) is not int
                    or r["post_count"] <= 0
                    or not valid_name(r["name"])
                ):
                    continue
                name, tag_id = r["name"], r["id"]
                if (
                    type(tag_id) is not int
                    or tag_id <= 0
                    or tags.setdefault(name, tag_id) != tag_id
                ):
                    raise ValueError("invalid or conflicting Danbooru tag ID")
            elif kind == "aliases" and r["status"] == "active":
                old, new = r["antecedent_name"], r["consequent_name"]
                if not valid_name(old) or not valid_name(new):
                    continue
                if links.setdefault(old, new) != new:
                    raise ValueError("conflicting active aliases")
    if len(set(tags.values())) != len(tags) or tags.keys() & links.keys():
        raise ValueError("ambiguous Danbooru identity")
    if tags.get(VERIFIED["tag"]) != VERIFIED["tag_id"]:
        raise ValueError("pinned identity missing")
    return tags, {a: t for a, t in links.items() if t in tags}


def build(cache, mapping, output, prints=None, refresh=False, ledger=LEDGER):
    labels = load_labels(mapping)
    spec = json.loads(ledger.read_bytes())
    if refresh:
        cache.mkdir(parents=True, exist_ok=False)
        spec["checked_utc"] = datetime.now(UTC).date().isoformat()
    tags, aliases = collect(
        (name.split("-")[0], page(cache, name, row, refresh))
        for name, row in spec["pages"].items()
    )
    raw = (json.dumps(spec, indent=2) + "\n").encode()
    if refresh:
        (cache / "ledger.json").write_bytes(raw)
    index = {
        "source": artist.SOURCE,
        "schema": artist.SCHEMA,
        "checked_utc": spec["checked_utc"],
        "tags": tags,
        "aliases": aliases,
        "model_sha256": MODEL_SHA256,
        "mapping_sha256": MAPPING_SHA256,
        "sources_sha256": sha256(raw).hexdigest(),
    }
    if prints:
        index["print_guard"] = artist.fit_guard(Corpus(prints))
    artist.validate(index, valid_name)
    names = artist.class_tags(index, labels)
    data = json.dumps(
        index,
        ensure_ascii=False,
        allow_nan=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode()
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("xb") as f:
        f.write(data)
    return {
        "tags": len(tags),
        "aliases": len(aliases),
        "classes": len(labels),
        "direct": len(set(labels) & tags.keys()),
        "via_alias": len(set(labels) & aliases.keys()),
        "mapped": sum(bool(n) for n in names),
        "unique_artists": len(set(names) - {None}),
        "missing": names.count(None),
        "sha256": sha256(data).hexdigest(),
        "bytes": len(data),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("cache", "mapping", "output"):
        parser.add_argument(name, type=Path)
    parser.add_argument(
        "--prints",
        type=Path,
        help="fit the CC0 print detector from a reviewed CMA manifest",
    )
    parser.add_argument("--ledger", type=Path, default=LEDGER)
    parser.add_argument(
        "--refresh",
        action="store_true",
        help="get a new snapshot into a new cache and write its ledger",
    )
    print(json.dumps(build(**vars(parser.parse_args())), indent=2))
