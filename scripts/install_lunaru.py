"""Install the V3 bridge into a separate, local Lunaru development checkout."""

import argparse
import hashlib
from pathlib import Path
from tempfile import NamedTemporaryFile

BRIDGE = Path(__file__).resolve().parents[1] / "integration/bridge.mjs"
SOURCE = "4bcb84c1f34de4661ac35c9c2b6db85ee8b0c1893272bfdd68235989bf3c0c71"
HOOK = """async function openLSE3(fromDetail=false){
 const src=fromDetail&&viewer.open?(big.currentSrc||big.src):null
 openModal('그림체 분석 · V3','<div id="analysis"></div>')
 const host=$('#analysis')
 try{
  const {mountV3}=await import('./lse/bridge.mjs')
  if(host.isConnected&&modal.open)mountV3(host,src,draft=>{
   studio=cleanDraft(draft)
   enterStudio()
  })
 }catch{
  host.textContent='V3 연동 파일을 확인하세요.'
 }
}
"""
PATCHES = [
    (
        "function openAnalysis(restoring=false){",
        HOOK + "function openAnalysis(restoring=false){",
    ),
    (
        '<small class="pilotBadge">테스트버전</small>',
        """<small class="pilotBadge">테스트버전</small><button type="button" data-act="lseV3" class="subtle" aria-label="V3 분석 열기">V3</button>""",
    ),
    (
        "case 'analysis':openAnalysis();break",
        """case 'analysis':openAnalysis();break
 case 'lseV3':openLSE3();break
 case 'lseV3Art':openLSE3(true);break""",
    ),
    (
        '<button class="sendStudio" data-act="transfer">',
        """<button class="sendStudio" data-act="lseV3Art">이 그림으로 V3 분석</button><button class="sendStudio" data-act="transfer">""",
    ),
]


def patch(original):
    if hashlib.sha256(original).hexdigest() != SOURCE:
        raise ValueError("expected unmodified Lunaru 24d21af public/app.mjs")
    app = original.decode()
    for before, after in PATCHES:
        if app.count(before) != 1:
            raise ValueError("Lunaru integration point changed")
        app = app.replace(before, after)
    return app.encode()


def install(root, html, digest=None):
    public = root.resolve() / "public"
    assets = public / "lse"
    source = public / "app.mjs"
    if not assets.is_dir() or any(p.is_symlink() for p in (public, assets, source)):
        raise ValueError("expected local Lunaru public/lse directory")
    original = source.read_bytes()
    app = patch(original)
    data = html.read_bytes()
    actual = hashlib.sha256(data).hexdigest()
    if digest and actual != digest:
        raise ValueError("unverified HTML digest")
    if any(
        marker not in data for marker in [b"lse:ready", b"lse:prompt", b"lse:image"]
    ):
        raise ValueError("expected a V3 Studio with the Lunaru integration protocol")
    bridge = BRIDGE.read_bytes()
    name = "v3.html"
    if b'"schema":"lse.illustration.4"' in data:
        # Retain internal action identifiers for compatibility with the existing Lunaru bridge.
        app = (
            app.replace(b" V3", b" V4")
            .replace(b"'V3 ", b"'V4 ")
            .replace(b'">V3<', b'">V4<')
            .replace(b'"V3 ', b'"V4 ')
        )
        bridge = (
            bridge.replace(b"/lse/v3.html", b"/lse/v4.html")
            .replace(b" V3", b" V4")
            .replace(b'"V3', b'"V4')
        )
        name = "v4.html"
    copies = {assets / "bridge.mjs": bridge, assets / name: data}
    for path in copies:
        if path.exists() or path.is_symlink():
            raise FileExistsError(path)
    for path, content in copies.items():
        with path.open("xb") as stream:
            stream.write(content)
    with NamedTemporaryFile(dir=public, delete=False) as stream:
        stream.write(app)
        temp = Path(stream.name)
    try:
        temp.chmod(source.stat().st_mode & 0o777)
        if source.read_bytes() != original:
            raise ValueError("public/app.mjs changed while installing")
        temp.replace(source)
    finally:
        temp.unlink(missing_ok=True)
    return actual


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("root", type=Path)
    p.add_argument("html", type=Path)
    p.add_argument(
        "--sha256", dest="digest", help="expected digest of the trusted Studio HTML"
    )
    print(install(**vars(p.parse_args())))
