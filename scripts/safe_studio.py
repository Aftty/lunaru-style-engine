"""Build an offline HTML artist-tag studio without embedding external weights."""

import argparse
import base64
import gzip
import html
import json
from hashlib import sha256
from pathlib import Path

from lse import __version__, artist, safebooru
from lse.bundle import ASSETS
from lse.kaloscope import MODEL_FILES, MODEL_SHA256, load_labels
from lse.safebooru import VERIFIED, registry

WEB = Path(__file__).resolve().parents[1] / "web"
RUNTIME = WEB / "node_modules/onnxruntime-web/dist"
MJS = "ort.wasm.bundle.min.mjs"
WASM = "ort-wasm-simd-threaded.wasm"
GPU_MJS = "ort.webgpu.bundle.min.mjs"
GPU_WASM = "ort-wasm-simd-threaded.jsep.wasm"
PIN = {
    GPU_MJS: "84b7de59dab2a4c81e48a3f8bdb7bcdf6024f532495a0e3679a7bea70444d62c",
    GPU_WASM: "ac0d8f1cfbf2732420ad78a86072b8507253c63885a61c3fd640b3055256d31d",
    MJS: "cace3b98bee45c1c40ed04e07b984fb66012acacb702e6aecd9008239bf35e99",
    WASM: "45eaee27761ad883742a8d4b8fce1538d60ce43b51adf1726fafccc59b8c1a15",
}


def binary(name, compress=False):
    data = (RUNTIME / name).read_bytes()
    if sha256(data).hexdigest() != PIN[name]:
        raise ValueError("runtime differs from approved ONNX Runtime Web 1.23.2")
    if name == GPU_WASM or compress:
        data = gzip.compress(data, compresslevel=6, mtime=0)
    return base64.b64encode(data).decode("ascii")


def source(file):
    return (ASSETS / file).read_text(encoding="utf-8")


def build(tags, mapping, output, danbooru=False, vision=None, v5=False):
    if v5:
        if vision or not danbooru:
            raise ValueError("V5 requires Danbooru tags without a museum model")
        from lse.v5 import SNAPSHOT_SHA256

        if sha256(tags.read_bytes()).hexdigest() != SNAPSHOT_SHA256:
            raise ValueError("unverified V5 tag snapshot")
    if vision and not danbooru:
        raise ValueError("the v3 vision model requires --danbooru")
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
        "weights": MODEL_FILES,
        "runtime": binary(MJS),
        "wasm": binary(WASM, compress=bool(vision or v5)),
        "compressed": bool(vision or v5),
        "worker": source("kaloscope-worker.js"),
    }
    if danbooru:
        safe["gpu"] = {"runtime": binary(GPU_MJS), "gzip": binary(GPU_WASM)}
    if v5:
        canonical = set(classes) - {None}
        if len(canonical) < 39000 or "print_guard" in index:
            raise ValueError(
                "expected 39,000+ active Danbooru artists without print references"
            )
        safe.update(
            v5=True,
            artists=len(canonical),
            vision={"sha256": "visual-300-v1", "dimensions": 300},
            worker=source("mobile-head.js")
            + "\n"
            + source("preprocess.js")
            + "\n"
            + safe["worker"],
            weights={
                **MODEL_FILES,
                "mobile": {
                    "size": 186229571,
                    "sha256": "0b0cf7a59c78fe9d48cc30f82badce147a5d3a35f8905b976dcc660d9cf6b71c",
                    "header": "1e75a248f600894491e59cbcf3e2001c0289c9f32694e9c180ae0a2cc360c8bc",
                },
            },
        )
        del safe["exact"]
    if vision:
        from lse.vision import controls, validate

        safe["vision"] = json.loads(vision.read_bytes())
        validate(safe["vision"])
        controls(safe["vision"])
    payload = json.dumps(
        {"safe": safe, "samples": []},
        ensure_ascii=False,
        allow_nan=False,
        separators=(",", ":"),
    ).replace("<", "\\u003c")
    notices = (WEB / "licenses/runtime-and-mapping.txt").read_text(encoding="utf-8")
    if danbooru:
        notices = (
            "The optional WebGPU path adds ort.webgpu.bundle.min.mjs and "
            "ort-wasm-simd-threaded.jsep.wasm from the same ONNX Runtime Web 1.23.2 "
            "package. MIT license and third-party notices follow.\n"
            "Artist tag and alias metadata from https://danbooru.donmai.us/ (tags, tag_aliases). "
            "LSE groups model outputs by active Danbooru artist tags. "
            "This does not grant rights to any posted artwork.\n\n" + notices
        )
    page = source("index.html").replace(
        "script-src 'unsafe-inline';",
        "script-src 'unsafe-inline' 'wasm-unsafe-eval' blob:; worker-src blob:; connect-src blob:;",
    )
    styles = source("style.css") + source("safe.css")
    app = source("safe.js")
    controls_html = source("safe-controls.html")
    if v5:
        page = page.replace(
            "Lunaru · 그림체 분석", "Lunaru Vision 5 · 작가 태그 분석"
        ).replace("<small>3.0</small>", "<small>5.0</small>")
        styles += "\n" + source("v4.css") + "\n" + source("v5.css")
        controls_html = (
            source("v5-controls.html")
            + '<details id="myArtists">'
            + source("v4-controls.html").split('<details id="myArtists">')[1]
        )
        app += "\n;\n" + source("profiles.js") + "\n;\n" + source("v5.js")
    if vision or v5:
        styles += "\n" + source("v3.css")
        app += "\n;\n" + source("v3.js")
    page = page.replace("/*THEME*/", styles)
    page = page.replace("<!--TAG_CONTROLS-->", controls_html)
    page = page.replace("/*ENGINE*/", source("visual.js") + source("preprocess.js"))
    page = page.replace("/*APP*/", source("app.js")).replace("/*SAFE_APP*/", app)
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
        "exact_posts": 0 if v5 else len(VERIFIED["posts"]),
        "distinct_artists": len(set(classes) - {None}),
        "snapshot_sha256": sha256(tags.read_bytes()).hexdigest(),
        "bytes": output.stat().st_size,
        "sha256": sha256(output.read_bytes()).hexdigest(),
    }


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    for arg in ["tags", "mapping", "output"]:
        cli.add_argument(arg, type=Path)
    cli.add_argument("--danbooru", action="store_true")
    cli.add_argument("--vision", type=Path, help="v3 vision model JSON for --danbooru")
    cli.add_argument("--v5", action="store_true")
    args = cli.parse_args()
    print(
        json.dumps(
            build(
                args.tags,
                args.mapping,
                args.output,
                args.danbooru,
                args.vision,
                args.v5,
            ),
            indent=2,
        )
    )
