"""Offline fixtures for the public HTML tag index. No image or network access."""

import json
from datetime import date
from email.message import Message
from io import BytesIO
from urllib.parse import quote

import pytest

from scripts import safe_tags


def row(name, id=9, cat=1, deprecated="false", count=10):
    return (
        f'<tr data-id="{id}" data-category="{cat}" data-is-deprecated="{deprecated}"'
        f' data-post-count="{count}"><td>'
        f'<a class="tag-type-1" href="/wiki_pages/{name}">?</a>'
        f'<a class="tag-type-1" href="/posts?tags={quote(name)}">different display spelling</a>'
        '<a href="/posts?tags=control+ai%3Anot_a_tag">Mistagged posts</a></td></tr>'
    )


def page(rows):
    return f'<table id="tags-table"><tbody>{rows}</tbody></table>'


def test_parse_artist_table():
    html = page(
        row("kasuga_(kasuga39)", 1433142)
        + row("name+suffix", 23)
        + row("a&b", 18)
        + row("stale", deprecated="true")
        + row("blank", count=0)
        + row("deleted", count=-1)
        + row("invalid", id="not-an-id")
        + row("wrong_category", cat=4)
        + row("copyright", cat=3)
        + row("general", cat=0)
        + row("missing", cat="")
        + row("bad_id", id=0)
    )
    assert safe_tags.parse_page(row("outside") + html) == {
        "kasuga_(kasuga39)": 1433142,
        "name+suffix": 23,
        "a&b": 18,
    }


def test_fail_closed():
    assert (
        safe_tags.parse_page(
            page(
                "".join(
                    row(t)
                    for t in (
                        "a b",
                        "order:score",
                        "-artist",
                        "~artist",
                        "*",
                        "a##b",
                        "CAPS",
                        "x" * 256,
                        "bad\x00",
                    )
                )
            )
        )
        == {}
    )
    for src in ("<html>sign in</html>", '<table id="tags-table">' + row("t")):
        with pytest.raises(ValueError, match="table"):
            safe_tags.parse_page(src)
    for href in (
        "https://other.example/posts?tags=redirect",
        "/posts?tags=a&amp;tags=b",
        "/posts?tags=a&amp;x=b",
    ):
        assert (
            safe_tags.parse_page(
                page(row("tag").replace('/posts?tags=tag"', href + '"'))
            )
            == {}
        )


def test_collect_exact_pin(monkeypatch):
    calls = []
    delays = []

    def fetch(params):
        calls.append(params)
        return [{"x": 1}, {"x": 1, "y": 2}, {"z": 3, "zz": 4}][len(calls) - 1]

    monkeypatch.setattr(safe_tags, "fetch", fetch)
    monkeypatch.setattr(safe_tags.time, "sleep", delays.append)
    result = safe_tags.collect(2, ["x", "z"])
    assert result["source"] == "https://safebooru.donmai.us/tags"
    date.fromisoformat(result["checked_utc"])
    assert result["tags"] == {"x": 1, "y": 2, "z": 3}
    assert calls == [
        {"search[order]": "count", "limit": 1000, "page": 1},
        {"search[order]": "count", "limit": 1000, "page": 2},
        {"search[name]": "z"},
    ]
    assert len(delays) == 2 and min(delays) >= 1.1


def test_no_partial_or_overwrite(tmp_path, monkeypatch):
    target = tmp_path / "tags.json"
    ledger = tmp_path / "post.json"
    ledger.write_text(json.dumps({"tag": "xx", "tag_id": 1}))
    monkeypatch.setattr(safe_tags, "LEDGER", ledger)
    monkeypatch.setattr(safe_tags.time, "sleep", lambda _: None)
    monkeypatch.setattr(safe_tags, "fetch", lambda params: {"xx": 1})
    monkeypatch.setattr(safe_tags.sys, "argv", ["safe_tags", str(target), "--pin", "x"])
    with pytest.raises(SystemExit):
        safe_tags.main()
    assert not target.exists()
    monkeypatch.setattr(safe_tags.sys, "argv", ["safe_tags", str(target)])
    safe_tags.main()
    assert json.loads(target.read_bytes())["tags"] == {"xx": 1}
    with pytest.raises(SystemExit):
        safe_tags.main()


def test_quota_and_conflicts(monkeypatch):
    monkeypatch.setattr(safe_tags.time, "sleep", lambda _: None)
    monkeypatch.setattr(
        safe_tags, "fetch", lambda _: pytest.fail("must reject before fetching")
    )
    for pages, pins in [(0, []), (41, []), (40, ["x"] * 6), (1, ["rating:g"])]:
        with pytest.raises(ValueError):
            safe_tags.collect(pages, pins)
    monkeypatch.setattr(safe_tags, "fetch", lambda _: {"one": 1})
    with pytest.raises(ValueError, match="no new"):
        safe_tags.collect(2, [])
    monkeypatch.setattr(safe_tags, "fetch", lambda _: {"one": 1, "two": 1})
    with pytest.raises(ValueError, match="conflict"):
        safe_tags.collect(1, [])


def test_http_source(monkeypatch):
    def urlopen(request, timeout):
        assert (
            request.full_url
            == "https://safebooru.donmai.us/tags?search%5Bcategory%5D=1&search%5Bname%5D=a%2Bb"
        )
        assert timeout > 0
        response = BytesIO(page(row("a+b")).encode())
        response.url = request.full_url
        response.headers = Message()
        response.headers["Content-Type"] = "text/html; charset=utf-8"
        return response

    monkeypatch.setattr(safe_tags, "urlopen", urlopen)
    assert safe_tags.fetch({"search[name]": "a+b"}) == {"a+b": 9}


def test_renamed_artist_fails(monkeypatch, tmp_path):
    with pytest.raises(ValueError, match="conflict"):
        safe_tags.parse_page(page(row("x", 1) + row("x", 2)))
    monkeypatch.setattr(safe_tags.time, "sleep", lambda _: None)
    monkeypatch.setattr(safe_tags, "fetch", lambda params: {"x": params["page"]})
    with pytest.raises(ValueError):
        safe_tags.collect(2, [])
    target = tmp_path / "tags.json"
    pinned = json.loads(safe_tags.LEDGER.read_bytes())
    monkeypatch.setattr(safe_tags.sys, "argv", ["safe_tags", str(target)])
    monkeypatch.setattr(
        safe_tags, "fetch", lambda _: {pinned["tag"]: pinned["tag_id"] + 1}
    )
    with pytest.raises(SystemExit):
        safe_tags.main()
    assert not target.exists()
