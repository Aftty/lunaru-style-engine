"""Package the offline illustration-only ONNX Studio."""

import argparse
import html
import json
from hashlib import sha256
from pathlib import Path

from lse import __version__
from lse.safebooru import registry
from lse.safevision import SafeVision

try:
    from .safe_studio import MJS, WASM, WEB, binary, source
except ImportError:
    from safe_studio import MJS, WASM, WEB, binary, source


def build(model, snapshot, output, credits_file=None):
    net = SafeVision(model)
    index = registry(snapshot)
    if any(index["tags"].get(k) != v for k, v in net.ids.items()):
        raise ValueError("model tags disagree with Safebooru")
    payload = {
        "safe": {
            "standalone": True,
            "source": index["source"],
            "tags": index["tags"],
            "checked_utc": index["checked_utc"],
            "version": __version__,
            "vision": net.info,
            "compressed": True,
            "runtime": binary(MJS),
            "wasm": binary(WASM, True),
        },
        "samples": [],
    }
    notices = (
        (WEB / "licenses/runtime-and-mapping.txt")
        .read_text()
        .split("Kaloscope 2.0 artist class mapping")[0]
    )
    credits = (credits_file or WEB.parent / "docs/V4-CREDITS.md").read_text(
        encoding="utf8"
    )
    if any(r["id"] not in credits for r in net.info["works"]):
        raise ValueError("missing credits for training sample")
    page = (
        source("index.html")
        .replace(
            "script-src 'unsafe-inline';",
            "script-src 'unsafe-inline' 'wasm-unsafe-eval' blob:; connect-src blob:;",
        )
        .replace("<small>3.0</small>", "<small>4.0</small>")
        .replace(
            "<title>Lunaru · 그림체 분석</title>",
            "<title>Lunaru Vision 4 · 그림체 분석</title>",
        )
    )
    page = page.replace(
        "/*THEME*/",
        "\n".join(source(name + ".css") for name in ("style", "safe", "v3", "v4")),
    )
    page = page.replace("<!--TAG_CONTROLS-->", source("v4-controls.html"))
    page = page.replace("/*ENGINE*/", source("visual.js")).replace(
        "/*APP*/", source("app.js")
    )
    page = page.replace(
        "/*SAFE_APP*/",
        source("profiles.js") + "\n" + source("v4.js") + "\n;\n" + source("v3.js"),
    )
    page = page.replace(
        "<!--NOTICES-->",
        '<details class="shell"><summary>모델 학습 자료와 라이선스 · ONNX Runtime Web</summary><pre>'
        + html.escape(credits + "\n" + notices)
        + "</pre></details>",
    )
    page = page.replace(
        "<!--PAYLOAD-->",
        json.dumps(
            payload, separators=(",", ":"), ensure_ascii=False, allow_nan=False
        ).replace("<", "\\u003c"),
    )
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("xb") as f:
        f.write(page.encode())
    return {
        "model": net.info["sha256"],
        "tags": len(index["tags"]),
        "trained": net.ids,
        "bytes": output.stat().st_size,
        "sha256": sha256(output.read_bytes()).hexdigest(),
    }


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    for key in ("model", "snapshot", "output"):
        cli.add_argument(key, type=Path)
    cli.add_argument(
        "--credits-file",
        type=Path,
        help="source, permissions and hashes for custom trained weights",
    )
    print(json.dumps(build(**vars(cli.parse_args())), indent=2))
