"""Identical decoding for curation, training and local inference."""

from hashlib import sha256
from io import BytesIO
from pathlib import Path

import numpy as np
from PIL import Image, ImageOps

LIMIT = 24 * 1024 * 1024
SIZES = {"tiny": 96, "mobilenet_v3_small": 224}


def read_image(path: Path, expected=None):
    with path.open("rb") as stream:
        data = stream.read(LIMIT + 1)
    return decode_image(data, expected)


def decode_image(data, expected=None):
    if len(data) > LIMIT:
        raise ValueError("image exceeds 24 MiB")
    digest = sha256(data).hexdigest()
    if expected is not None and digest != expected:
        raise ValueError("image changed since approval")
    try:
        with Image.open(BytesIO(data), formats=["JPEG", "PNG", "WEBP"]) as im:
            if im.width * im.height > 20_000_000 or getattr(im, "is_animated", False):
                raise ValueError("oversized or animated image")
            rgba = ImageOps.exif_transpose(im).convert("RGBA")
            base = Image.new("RGB", rgba.size, "white")
            base.paste(rgba, mask=rgba.getchannel("A"))
            return base, digest
    except (Image.DecompressionBombError, OSError, SyntaxError, OverflowError) as exc:
        raise ValueError("invalid image") from exc


def tensor(path: Path, arch: str, digest=None):
    import torch

    rgb, _ = read_image(path, digest)
    size = SIZES[arch]
    square = ImageOps.pad(
        rgb, (size, size), method=Image.Resampling.BICUBIC, color="white"
    )
    x = np.asarray(square, dtype=np.float32) / 255
    x = (x - np.array([0.485, 0.456, 0.406], np.float32)) / np.array(
        [0.229, 0.224, 0.225], np.float32
    )
    return torch.from_numpy(x.transpose(2, 0, 1).copy())


def signature(rgb):
    # Combine horizontal gradients with a small colour thumbnail to catch re-encodes.
    a = np.asarray(rgb.convert("L").resize((17, 16), Image.Resampling.LANCZOS))
    bits = np.packbits(a[:, 1:] > a[:, :-1]).tobytes()
    thumb = np.asarray(rgb.resize((12, 12), Image.Resampling.BOX), dtype=np.float32)
    return int.from_bytes(bits, "big"), thumb


def similar(a, b):
    distance = (a[0] ^ b[0]).bit_count()
    mae = np.abs(a[1] - b[1]).mean()
    return mae <= 3 or (distance <= 12 and mae <= 18)
