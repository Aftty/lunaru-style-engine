"""Build a local Safebooru artist-tag index from the official HTML tag list.

python scripts/safe_tags.py data/safe.json --pages 40 --pin utagawa_hiroshige

Pages are ordered by post count. The CLI always verifies the artist in the
shipped exact-post ledger. Repeat --pin for additional exact names. Site-wide
post counts establish neither general-rated coverage nor permission to train.
Only HTML tag metadata is fetched.
"""

import argparse
import json
import sys
import time
from datetime import UTC, datetime
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import parse_qs, urlencode
from urllib.request import Request, urlopen

from lse.safebooru import HOST, valid_name

SOURCE = HOST + "/tags"
MAX_BYTES = 6 * 1024 * 1024
LEDGER = Path(__file__).resolve().parents[1] / "lse" / "safebooru.json"
AGENT = "LunaruStyleEngine/2.0 (https://github.com/Aftty/lunaru-style-engine)"


class TagRows(HTMLParser):
    def __init__(self):
        super().__init__()
        self.current = None
        self.tags = {}
        self.closed_table = False
        self.in_table = False

    def handle_starttag(self, tag, attrs):
        if tag == "table":
            self.in_table = dict(attrs).get("id") == "tags-table"
        if not self.in_table:
            return
        if tag == "tr":
            self.current = None
            row = dict(attrs)
            if (
                row.get("data-category") != "1"
                or row.get("data-is-deprecated") != "false"
            ):
                return
            try:
                count = int(row["data-post-count"])
                tag_id = int(row["data-id"])
            except (KeyError, ValueError, TypeError):
                return
            if count > 0 and tag_id > 0:
                self.current = tag_id
        elif tag == "a" and self.current:
            href = dict(attrs).get("href") or ""
            if not href.startswith("/posts?tags=") or "#" in href:
                return
            query = parse_qs(
                href.partition("?")[2], keep_blank_values=True, errors="strict"
            )
            names = query.get("tags", [])
            if len(query) == len(names) == 1 and valid_name(names[0]):
                if self.tags.setdefault(names[0], self.current) != self.current:
                    raise ValueError("conflicting artist tag IDs")
                self.current = None

    def handle_endtag(self, tag):
        if tag == "tr":
            self.current = None
        if tag == "table" and self.in_table:
            self.closed_table = True
            self.in_table = False


def parse_page(html):
    parser = TagRows()
    parser.feed(html)
    parser.close()
    if not parser.closed_table:
        raise ValueError("missing or incomplete Safebooru tag table")
    return parser.tags


def fetch(params):
    url = SOURCE + "?" + urlencode({"search[category]": 1, **params})
    request = Request(url, headers={"User-Agent": AGENT})
    with urlopen(request, timeout=35) as response:
        if response.url != url or response.headers.get_content_type() != "text/html":
            raise ValueError("unexpected Safebooru response")
        data = response.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise ValueError("tag response too large")
    return parse_page(data.decode("utf-8"))


def collect(pages, pins):
    if not 1 <= pages <= 40 or pages + len(pins) > 45:
        raise ValueError("use 1–40 pages and at most 45 requests")
    if not all(valid_name(name) for name in pins):
        raise ValueError("unsafe pinned name")
    tags = {}
    for page in range(1, pages + 1):
        if page > 1:
            time.sleep(1.2)
        rows = fetch({"search[order]": "count", "limit": 1000, "page": page})
        if not rows or rows.keys() <= tags.keys():
            raise ValueError(f"no new artists on page {page}")
        for tag, tag_id in rows.items():
            if tags.setdefault(tag, tag_id) != tag_id:
                raise ValueError("artist tag changed during retrieval")
        print(f"Page {page}/{pages}: {len(tags)} tags", file=sys.stderr)
    for name in pins:
        if name not in tags:
            time.sleep(1.2)
            exact = fetch({"search[name]": name})
            if name not in exact:
                raise ValueError(f"artist tag not confirmed: {name}")
            tags[name] = exact[name]
    if len(set(tags.values())) != len(tags):
        raise ValueError("tag ID conflict, check for upstream renames")
    return {
        "source": SOURCE,
        "checked_utc": datetime.now(UTC).date().isoformat(),
        "tags": tags,
    }


def main():
    cli = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    cli.add_argument("output", type=Path)
    cli.add_argument(
        "--pages", type=int, default=1, help="1–40 pages, 1,000 rows each (default 1)"
    )
    cli.add_argument(
        "--pin",
        action="append",
        default=[],
        help="require an exact artist tag (45 requests total)",
    )
    args = cli.parse_args()
    if args.output.exists():
        cli.error("output already exists")
    try:
        ledger = json.loads(LEDGER.read_bytes())
        required = ledger["tag"]
        result = collect(args.pages, list(dict.fromkeys([required, *args.pin])))
        if result["tags"][required] != ledger["tag_id"]:
            raise ValueError("recheck artist identity against the packaged ledger")
        args.output.parent.mkdir(exist_ok=True, parents=True)
        with args.output.open("x", encoding="utf-8") as output:
            json.dump(result, output, ensure_ascii=False, sort_keys=True)
            output.write("\n")
    except (ValueError, OSError) as exc:
        cli.error(str(exc))


if __name__ == "__main__":
    main()
