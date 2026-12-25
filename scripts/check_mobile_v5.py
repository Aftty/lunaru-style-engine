"""Cross-check the streamed JavaScript head against the pinned INT8 ONNX in Python."""

import argparse
import hashlib
import json
import subprocess
import tempfile
from pathlib import Path

import numpy as np
import onnxruntime as ort

from lse.images import read_image
from lse.kaloscope import MODEL_FILES, _full_view, _preprocess

ROOT = Path(__file__).resolve().parents[1]
MOBILE_HASH = "0b0cf7a59c78fe9d48cc30f82badce147a5d3a35f8905b976dcc660d9cf6b71c"
HEADER_HASH = "1e75a248f600894491e59cbcf3e2001c0289c9f32694e9c180ae0a2cc360c8bc"


def check(mobile, source, dataset, bench=False):
    for path, digest in [
        (source, MODEL_FILES["int8"]["sha256"]),
        (mobile, MOBILE_HASH),
    ]:
        with path.open("rb") as stream:
            if hashlib.file_digest(stream, "sha256").hexdigest() != digest:
                raise ValueError("unexpected model digest")
    manifest = json.loads((ROOT / "docs/v4data.json").read_bytes())
    images = [manifest["images"][i] for i in (0, 11, 12, 21, 24)]
    tensors = []
    for row in images:
        rgb, _ = read_image(dataset / row["file"], row["sha256"])
        tensors.extend((_preprocess(rgb), _full_view(rgb)))

    def run(model):
        opts = ort.SessionOptions()
        opts.intra_op_num_threads = 2
        opts.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_BASIC
        session = ort.InferenceSession(
            model, sess_options=opts, providers=["CPUExecutionProvider"]
        )
        name = session.get_inputs()[0].name
        return np.concatenate([session.run(None, {name: t})[0] for t in tensors])

    expected = run(str(source))
    with mobile.open("rb") as stream:
        size = int.from_bytes(stream.read(4096)[8:12], "little")
        encoded = run(stream.read(size))
    wasm = {}
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        encoded.astype("<f4").tofile(root / "input.bin")
        output = subprocess.check_output(
            [
                "node",
                ROOT / "web/mobile-head.test.mjs",
                mobile,
                HEADER_HASH,
                root,
            ]
        )
        actual = np.fromfile(root / "output.bin", dtype="<f4").reshape(expected.shape)
        if bench:
            tensors[0].astype("<f4").tofile(root / "pixels.bin")
            for label, path, pin in (
                ("int8", source, MODEL_FILES["int8"]["sha256"]),
                ("mobile", mobile, HEADER_HASH),
            ):
                wasm[label] = json.loads(
                    subprocess.check_output(
                        [
                            "node",
                            ROOT / "web/mobile-head.test.mjs",
                            path,
                            pin,
                            root,
                            label,
                        ]
                    )
                )
                if wasm[label]["top1"] != expected[0].argmax():
                    raise ValueError("WASM first-view top prediction differs")
    error = np.abs(actual - expected)
    a, b = (np.argsort(-x, axis=1, kind="stable")[:, :25] for x in (expected, actual))
    if (
        not np.isfinite(actual).all()
        or error.max() > 0.001
        or not np.array_equal(a[:, :1], b[:, :1])
    ):
        raise ValueError("mobile logits differ from INT8 ONNX")
    return {
        "mobile_sha256": MOBILE_HASH,
        "reference_sha256": MODEL_FILES["int8"]["sha256"],
        "images": [row["sha256"] for row in images],
        "views": ["center", "full"],
        "shape": list(expected.shape),
        "onnxruntime_cpu": ort.__version__,
        "max_abs_logit_error": float(error.max()),
        "mean_abs_logit_error": float(error.mean()),
        "identical_order": {
            str(k): int((a[:, :k] == b[:, :k]).all(axis=1).sum()) for k in (1, 5, 25)
        },
        "node_wasm_first_image_center": wasm,
        **json.loads(output),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("mobile", "source", "dataset"):
        parser.add_argument(key, type=Path)
    parser.add_argument(
        "--bench",
        action="store_true",
        help="measure Node WASM peak RSS on first image in isolated processes",
    )
    print(json.dumps(check(**vars(parser.parse_args())), indent=2))
