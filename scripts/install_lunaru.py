"""Install the Vision bridge into a separate, local Lunaru development checkout."""

import argparse
import hashlib
import re
from pathlib import Path
from tempfile import NamedTemporaryFile

BRIDGE = Path(__file__).resolve().parents[1] / "integration/bridge.mjs"
SOURCE = "4bcb84c1f34de4661ac35c9c2b6db85ee8b0c1893272bfdd68235989bf3c0c71"
HOOK = """async function openLSE3(fromDetail=false){
 const src=fromDetail&&viewer.open?(big.currentSrc||big.src):null
 openModal('그림체 분석 · @VISION@','<div id="analysis"></div>')
 const host=$('#analysis')
 try{
  const {mountV3}=await import('./lse/bridge.mjs')
  if(host.isConnected&&modal.open)mountV3(host,src,draft=>{
   studio=cleanDraft(draft)
   enterStudio()
  },'@VISION@')
 }catch{
  host.textContent='@VISION@ 연동 파일을 확인하세요.'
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
        """<small class="pilotBadge">테스트버전</small><button type="button" data-act="lseV3" class="subtle" aria-label="@VISION@ 분석 열기">@VISION@</button>""",
    ),
    (
        "case 'analysis':openAnalysis();break",
        """case 'analysis':openAnalysis();break
 case 'lseV3':openLSE3();break
 case 'lseV3Art':openLSE3(true);break""",
    ),
    (
        '<button class="sendStudio" data-act="transfer">',
        """<button class="sendStudio" data-act="lseV3Art">이 그림으로 @VISION@ 분석</button><button class="sendStudio" data-act="transfer">""",
    ),
]


def studio_version(data):
    if not all(
        marker in data for marker in (b"lse:ready", b"lse:prompt", b"lse:image")
    ):
        raise ValueError("expected a Studio with the Lunaru integration protocol")
    if re.search(rb'"v5"\s*:\s*true\b', data):
        return "V5"
    if re.search(rb'"schema"\s*:\s*"lse.illustration.4"', data):
        return "V4"
    return "V3"


def patch(original, version="V3"):
    if version not in ("V3", "V4", "V5"):
        raise ValueError("expected V3, V4 or V5")
    if hashlib.sha256(original).hexdigest() != SOURCE:
        raise ValueError("expected unmodified Lunaru 24d21af public/app.mjs")
    app = original.decode()
    for before, after in PATCHES:
        if app.count(before) != 1:
            raise ValueError("Lunaru integration point changed")
        app = app.replace(before, after.replace("@VISION@", version))
    return app.encode()


def install(root, html, digest=None):
    public = root.resolve() / "public"
    assets = public / "lse"
    source = public / "app.mjs"
    if not assets.is_dir() or any(p.is_symlink() for p in (public, assets, source)):
        raise ValueError("expected local Lunaru public/lse directory")
    original = source.read_bytes()
    data = html.read_bytes()
    actual = hashlib.sha256(data).hexdigest()
    if digest and actual != digest:
        raise ValueError("unverified HTML digest")
    version = studio_version(data)
    app = patch(original, version)
    name = version.lower() + ".html"
    bridge = BRIDGE.read_bytes()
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
