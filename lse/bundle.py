"""Generate an offline single-file studio. Images are included only on explicit request."""

import base64
import json
from hashlib import sha256
from io import BytesIO
from pathlib import Path

from PIL import Image

from .data import CMA_MANIFESTS, resolve
from .gallery import check_corpus
from .images import read_image

ASSETS = Path(__file__).with_name("studio")


CMA_TITLES = {
    "1948.307": "욧카이치, 미에강의 풍경",
    "1948.306": "쇼노의 소나기",
    "1943.5": "모란 바구니",
    "1985.317": "간바라의 저녁 눈",
}


def preview(image, side, lossless=False):
    image.thumbnail((side, side), Image.Resampling.LANCZOS)
    data = BytesIO()
    if lossless:
        image.save(data, format="PNG")
        return "data:image/png;base64," + base64.b64encode(data.getvalue()).decode(
            "ascii"
        )
    image.save(data, format="JPEG", quality=89, optimize=True)
    return "data:image/jpeg;base64," + base64.b64encode(data.getvalue()).decode("ascii")


def build(corpus, gallery, output, samples, thumbnails=False):
    check_corpus(gallery, corpus)
    if len(samples) > 12:
        raise ValueError("up to 12 local samples allowed")
    model = dict(gallery)
    model.pop("trials")
    pictures = {}
    if thumbnails:
        for r in corpus.parts["train"]:
            im, _ = read_image(resolve(corpus.root, r["file"]), r["sha256"])
            pictures[r["sha256"]] = preview(im, 360)
    examples = []
    works = (
        {r["sha256"]: r for part in corpus.parts.values() for r in part}
        if corpus.id in CMA_MANIFESTS
        else {}
    )
    for path in samples:
        im, digest = read_image(path)
        name = path.name
        credit = ""
        if digest in works:
            item = works[digest]
            name = CMA_TITLES.get(item["accession"], name)
            credit = item["label"] + " · " + item["accession"]
        examples.append(
            {
                "name": name,
                "credit": credit,
                "image": preview(im, 1400, lossless=True),
                "id": digest,
            }
        )

    def source(name):
        return (ASSETS / name).read_text(encoding="utf-8")

    payload = json.dumps(
        {
            "model": model,
            "pictures": pictures,
            "samples": examples,
            "cma": corpus.id in CMA_MANIFESTS,
        },
        ensure_ascii=False,
        allow_nan=False,
        separators=(",", ":"),
    )
    page = source("index.html").replace("/*THEME*/", source("style.css"))
    page = page.replace("/*ENGINE*/", source("visual.js")).replace(
        "/*APP*/", source("app.js")
    )
    page = page.replace("<!--PAYLOAD-->", payload.replace("<", "\\u003c"))
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("x", encoding="utf-8") as f:
        f.write(page)
    return {
        "bytes": output.stat().st_size,
        "sha256": sha256(output.read_bytes()).hexdigest(),
        "examples": len(examples),
        "thumbnails": len(pictures),
        "works": len(gallery["works"]),
    }
