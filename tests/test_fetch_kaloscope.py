"""Exercise the pinned fetcher without network access or external weights."""

import hashlib
import io

import pytest

from scripts import fetch_kaloscope as dl


@pytest.fixture
def downloads(monkeypatch):
    calls = []
    payloads = {}
    for attr, spec in (("MAPPING", dl.MAPPING), ("MODEL", dl.MODEL)):
        name, remote = spec[:2]
        data = b"example-" + name.encode()
        payloads[f"{dl.ROOT}/{remote}"] = data
        monkeypatch.setattr(
            dl, attr, (name, remote, len(data), hashlib.sha256(data).hexdigest())
        )

    def respond(request, timeout):
        calls.append(request.full_url)
        return io.BytesIO(payloads[request.full_url])

    monkeypatch.setattr(dl, "urlopen", respond)
    return calls, payloads


def test_default_and_opt_in(downloads, tmp_path):
    calls, files = downloads
    data = tmp_path / "data"
    report = dl.fetch(data)
    assert len(calls) == 1 and dl.REVISION in calls[0]
    assert report["files"][0]["source"] == calls[0]
    assert (data / "mapping.csv").read_bytes() == files[calls[0]]
    assert not (data / "kaloscope.onnx").exists()
    report = dl.fetch(data, with_model=True)
    assert [r["status"] for r in report["files"]] == ["verified_existing", "downloaded"]
    dl.fetch(data, with_model=True)
    assert len(calls) == 2 and (data / "kaloscope.onnx").read_bytes() == files[calls[1]]


def test_existing_wrong_digest(downloads, tmp_path):
    content = b"x" * dl.MAPPING[2]
    target = tmp_path / "mapping.csv"
    target.write_bytes(content)
    with pytest.raises(FileExistsError):
        dl.fetch(tmp_path)
    assert target.read_bytes() == content and not downloads[0]


@pytest.mark.parametrize("kind", ["short", "large", "wrong", "timeout", "race"])
def test_failure_preserves_other_files(tmp_path, downloads, monkeypatch, kind):
    target = tmp_path / "mapping.csv"
    content = next(iter(downloads[1].values()))

    def respond(request, timeout):
        if kind == "timeout":
            raise TimeoutError
        if kind == "race":
            target.write_bytes(b"other")
        return io.BytesIO(
            {
                "short": content[:-1],
                "large": content + b"x",
                "wrong": content[::-1],
            }.get(kind, content)
        )

    monkeypatch.setattr(dl, "urlopen", respond)
    with pytest.raises((ValueError, TimeoutError, FileExistsError)):
        dl.fetch(tmp_path)
    assert not list(tmp_path.glob("*.part"))
    if kind == "race":
        assert target.read_bytes() == b"other"
    else:
        assert not target.exists()
