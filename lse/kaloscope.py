"""Optional CPU inference for the pinned Kaloscope v2.0 ONNX model. No downloads."""

import csv
import hashlib
from io import StringIO
from pathlib import Path

import numpy as np
from PIL import Image

from .images import read_image

# DraconicDragon/Kaloscope-onnx, 9943edc1, v2.0 (model LFS object and raw CSV).
MODEL_SHA256 = "b50ab39b8986a2da9c4070226fb7f1009a34896ddf3c316156a84c64b0433219"
MAPPING_SHA256 = "45aa78dacd9751de1c7a7293237845072c093dc915b72f1d4b5597ea2ff92cd4"
# The converted files store weights compactly and retain float32 I/O and activations.
MODEL_FILES = {
    "fp32": {"size": 733886867, "sha256": MODEL_SHA256},
    "fp16": {
        "size": 368215760,
        "sha256": "1fea1dc7f012e3c3f4613f80c9264b27a28959ad92f66c468d00f96e58f67755",
    },
    "int8": {
        "size": 186225747,
        "sha256": "9fbc1f83e503000e0da4430a2ef67729721bd705984c5dac7f529b94dce0eb91",
    },
}
CLASSES = 39261
SIDE = 448


def _labels(raw, count):
    rows = csv.reader(StringIO(raw.decode("utf-8"), newline=""), strict=True)
    if next(rows, None) != ["class_id", "class_name"]:
        raise ValueError("invalid class mapping header")
    labels = []
    for index, row in enumerate(rows):
        if (
            len(row) != 2
            or row[0] != str(index)
            or not row[1]
            or any(c.isspace() for c in row[1])
        ):
            raise ValueError("invalid class mapping row")
        labels.append(row[1])
    if len(labels) != count or len(set(labels)) != count:
        raise ValueError("wrong class count or duplicate tag")
    return tuple(labels)


def load_labels(path: Path) -> tuple[str, ...]:
    """Validate the pinned v2.0 CSV before returning tags in class order."""
    with path.open("rb") as stream:
        raw = stream.read(1_000_001)
    if hashlib.sha256(raw).hexdigest() != MAPPING_SHA256:
        raise ValueError("mapping.csv SHA-256 mismatch")
    return _labels(raw, CLASSES)


def _check_io(session):
    inputs, outputs = session.get_inputs(), session.get_outputs()
    for nodes, dims in ((inputs, [3, SIDE, SIDE]), (outputs, [CLASSES])):
        if len(nodes) != 1 or nodes[0].type != "tensor(float)":
            raise ValueError("expected one float32 input and output")
        shape = nodes[0].shape
        if (
            not shape
            or shape[1:] != dims
            or (isinstance(shape[0], int) and shape[0] != 1)
        ):
            raise ValueError("unexpected Kaloscope tensor shape")
    return inputs[0].name, outputs[0].name


def _preprocess(image):
    # LSNet-XL-448 uses crop_pct=0.9. Match the short-side resize and
    # rounded center crop, while bounding the intermediate on panoramas.
    short = min(image.size)
    if short < 8:
        return None
    if max(image.size) > 8 * short:
        x, y = ((n - short) // 2 for n in image.size)
        image = image.crop((x, y, x + short, y + short))
    resize = int(SIDE / 0.9)
    size = tuple(n * resize // short for n in image.size)
    scaled = image.resize(size, Image.Resampling.BICUBIC)
    x, y = (round((n - SIDE) / 2) for n in size)
    return _normalize(scaled.crop((x, y, x + SIDE, y + SIDE)))


def _full_view(image):
    """Letterbox the whole frame, using at least one pixel on the short axis."""
    longest = max(image.size)
    w, h = (max(1, round(d / longest * SIDE)) for d in image.size)
    im = Image.new("RGB", (SIDE, SIDE), "white")
    im.paste(
        image.resize((w, h), Image.Resampling.BICUBIC),
        (round((SIDE - w) / 2), round((SIDE - h) / 2)),
    )
    return _normalize(im)


def _normalize(image):
    rgb = np.array(image, dtype=np.float32)
    if np.ptp(rgb, axis=(0, 1)).max() < 8:
        return None
    rgb /= 255
    rgb -= (0.485, 0.456, 0.406)
    rgb /= (0.229, 0.224, 0.225)
    return rgb.transpose(2, 0, 1)[None].copy()


def _rank(logits, labels, limit, min_score):
    if logits.shape != (1, len(labels)) or not np.isfinite(logits).all():
        raise ValueError("invalid Kaloscope logits")
    scores = logits[0].astype(np.float64)
    order = np.argsort(-scores, kind="stable")
    if scores[order[0]] - scores[order[1]] <= 1e-7:
        return []
    scores = np.exp(scores - scores.max())
    scores /= scores.sum()
    return [
        {"class_id": int(i), "tag": labels[i], "score": float(scores[i])}
        for i in order[:limit]
        if scores[i] >= min_score
    ]


class Kaloscope:
    """Read only the verified local files. Scores rank classes, not authorship."""

    def __init__(self, directory: Path, *, model=None, mapping=None):
        self.labels = load_labels(
            mapping if mapping is not None else directory / "mapping.csv"
        )
        if model is None:
            model = directory / "kaloscope.onnx"
        with model.open("rb") as stream:
            self.sha256 = hashlib.file_digest(stream, "sha256").hexdigest()
        if self.sha256 == MODEL_SHA256:
            self.storage = "fp32"
        else:
            self.storage = next(
                (
                    key
                    for key, spec in MODEL_FILES.items()
                    if spec["sha256"] == self.sha256
                ),
                None,
            )
            if not self.storage:
                raise ValueError("kaloscope.onnx SHA-256 mismatch")
        import onnxruntime as ort

        options = ort.SessionOptions()
        options.intra_op_num_threads = 2
        options.inter_op_num_threads = 1
        self.session = ort.InferenceSession(
            str(model), sess_options=options, providers=["CPUExecutionProvider"]
        )
        self.input_name, self.output_name = _check_io(self.session)

    def predict_views(self, rgb):
        if rgb.mode != "RGB":
            raise ValueError("expected decoded RGB")
        center = _preprocess(rgb)
        if center is None:
            return None
        full = _full_view(rgb)
        if full is None:
            return None
        return np.concatenate(
            [
                self.session.run([self.output_name], {self.input_name: view})[0]
                for view in (center, full)
            ]
        )

    def rank(self, image: Path | Image.Image, limit=5, min_score=0.0):
        if type(limit) is not int or not 1 <= limit <= 25 or not 0 <= min_score <= 1:
            raise ValueError("limit must be 1 to 25 and min_score must be 0 to 1")
        rgb = image if isinstance(image, Image.Image) else read_image(image)[0]
        if rgb.mode != "RGB":
            raise ValueError("expected decoded RGB")
        tensor = _preprocess(rgb)
        if tensor is None:
            return []
        (logits,) = self.session.run([self.output_name], {self.input_name: tensor})
        return _rank(logits, self.labels, limit, min_score)
