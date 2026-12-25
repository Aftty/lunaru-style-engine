"""Local installer with tiny simulated Studio files and a pinned shell fixture."""

from hashlib import sha256

import pytest

from scripts import install_lunaru as installer

HANDSHAKE = b"lse:ready lse:image lse:prompt"


@pytest.fixture
def shell(tmp_path, monkeypatch):
    public = tmp_path / "public"
    (public / "lse").mkdir(parents=True)
    raw = (
        "V3 outside integration\n" + "\n".join(k for k, _ in installer.PATCHES)
    ).encode()
    (public / "app.mjs").write_bytes(raw)
    monkeypatch.setattr(installer, "SOURCE", sha256(raw).hexdigest())
    return public


@pytest.mark.parametrize(
    "marker,version",
    [
        (b"", "V3"),
        (b'"schema":"lse.illustration.4"', "V4"),
        (b'"v5": true', "V5"),
        (b'"v5":true, "schema":"lse.illustration.4"', "V5"),
    ],
)
def test_install_studio(shell, marker, version):
    html = shell.parent / "vision.html"
    data = b"{" + marker + b"}" + HANDSHAKE
    html.write_bytes(data)
    digest = sha256(data).hexdigest()
    assert installer.install(shell.parent, html, digest) == digest
    assert (shell / "lse" / f"{version.lower()}.html").read_bytes() == data
    assert (shell / "lse" / "bridge.mjs").read_bytes() == installer.BRIDGE.read_bytes()
    text = (shell / "app.mjs").read_text()
    assert text.startswith("V3 outside integration")
    assert f">{version}</button>" in text
    assert f"이 그림으로 {version} 분석" in text
    assert f"}},'{version}')" in text
    assert "@VISION@" not in text


@pytest.mark.parametrize("case", ["invalid", "digest", "exists", "changed"])
def test_no_overwrite_on_failure(shell, case):
    html = shell.parent / "vision.html"
    html.write_bytes(b'{"v5":true}' + (b"" if case == "invalid" else HANDSHAKE))
    digest = "invalid" if case == "digest" else None
    if case == "exists":
        (shell / "lse" / "v5.html").write_bytes(b"existing")
    if case == "changed":
        (shell / "app.mjs").write_text("changed")

    def snapshot():
        return {p: p.read_bytes() for p in shell.rglob("*") if p.is_file()}

    original = snapshot()
    with pytest.raises(FileExistsError if case == "exists" else ValueError):
        installer.install(shell.parent, html, digest)
    assert snapshot() == original
