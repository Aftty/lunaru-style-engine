"""Build an offline HTML artist-tag studio without embedding external weights."""

import argparse
import base64
import html
import json
from hashlib import sha256
from pathlib import Path

from lse import __version__, artist, safebooru
from lse.bundle import ASSETS
from lse.kaloscope import MODEL_SHA256, load_labels
from lse.safebooru import VERIFIED, registry

WEB = Path(__file__).resolve().parents[1] / "web"
RUNTIME = WEB / "node_modules/onnxruntime-web/dist"
MJS = "ort.wasm.bundle.min.mjs"
WASM = "ort-wasm-simd-threaded.wasm"
PIN = {
    MJS: "cace3b98bee45c1c40ed04e07b984fb66012acacb702e6aecd9008239bf35e99",
    WASM: "45eaee27761ad883742a8d4b8fce1538d60ce43b51adf1726fafccc59b8c1a15",
}


def binary(name):
    data = (RUNTIME / name).read_bytes()
    if sha256(data).hexdigest() != PIN[name]:
        raise ValueError("runtime differs from approved ONNX Runtime Web 1.23.2")
    return base64.b64encode(data).decode("ascii")


def source(file):
    return (ASSETS / file).read_text(encoding="utf-8")


def build(tags, mapping, output, danbooru=False):
    index = registry(tags, artist.HOST if danbooru else safebooru.HOST)
    labels = load_labels(mapping)
    classes = artist.class_tags(index, labels)
    if classes[14315] != VERIFIED["tag"]:
        raise ValueError("recheck pinned artist class")
    safe = {
        **index,
        "classes": classes,
        "exact": VERIFIED,
        "version": __version__,
        "hash": MODEL_SHA256,
        "runtime": binary(MJS),
        "wasm": binary(WASM),
        "worker": source("kaloscope-worker.js"),
    }
    payload = json.dumps(
        {"safe": safe, "samples": []},
        ensure_ascii=False,
        allow_nan=False,
        separators=(",", ":"),
    ).replace("<", "\\u003c")
    notices = (WEB / "licenses/runtime-and-mapping.txt").read_text(encoding="utf-8")
    if danbooru:
        notices = (
            "Artist tag and alias metadata from https://danbooru.donmai.us/ (tags, tag_aliases). "
            "LSE groups model outputs by active Danbooru artist tags. "
            "This does not grant rights to any posted artwork.\n\n" + notices
        )
    page = source("index.html").replace(
        "script-src 'unsafe-inline';",
        "script-src 'unsafe-inline' 'wasm-unsafe-eval' blob:; worker-src blob:; connect-src blob:;",
    )
    page = page.replace("/*THEME*/", source("style.css") + source("safe.css"))
    page = page.replace("<!--TAG_CONTROLS-->", source("safe-controls.html"))
    page = page.replace("/*ENGINE*/", source("visual.js") + source("preprocess.js"))
    page = page.replace("/*APP*/", source("app.js")).replace(
        "/*SAFE_APP*/", source("safe.js")
    )
    page = page.replace(
        "<!--NOTICES-->",
        '<details class="shell"><summary>ONNX Runtime Web · Kaloscope 라이선스 및 출처</summary><pre>'
        + html.escape(notices)
        + "</pre></details>",
    )
    page = page.replace("<!--PAYLOAD-->", payload)
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("x", encoding="utf-8", newline="\n") as out:
        out.write(page)
    return {
        "tags": len(index["tags"]),
        "indexed_classes": sum(bool(t) for t in classes),
        "classes": len(labels),
        "exact_posts": len(VERIFIED["posts"]),
        "snapshot_sha256": sha256(tags.read_bytes()).hexdigest(),
        "bytes": output.stat().st_size,
        "sha256": sha256(output.read_bytes()).hexdigest(),
    }


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    for arg in ["tags", "mapping", "output"]:
        cli.add_argument(arg, type=Path)
    cli.add_argument("--danbooru", action="store_true")
    args = cli.parse_args()
    print(
        json.dumps(build(args.tags, args.mapping, args.output, args.danbooru), indent=2)
    )
