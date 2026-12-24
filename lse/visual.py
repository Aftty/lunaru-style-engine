"""Versioned pixel measurements and texture descriptors shared with studio/visual.js."""

from dataclasses import dataclass

import numpy as np
from PIL import Image

SIDE = 192
# RGB, opponent colour, saturation, luminance, then three scales of local structure.
BLOCKS = (64, 64, 12, 16, 48, 48, 48)


@dataclass
class Features:
    report: dict
    vector: np.ndarray


def sample(image: Image.Image):
    """At most 192px on the long edge, 16 samples per output pixel."""
    w, h = image.size
    scale = min(1, SIDE / max(w, h))
    nw, nh = max(1, int(w * scale + 0.5)), max(1, int(h * scale + 0.5))
    a = np.asarray(image)
    if (nw, nh) == (w, h):
        return a.astype(np.int32)
    x = ((np.arange(nw * 4) * 2 + 1) * w) // (nw * 8)
    y = ((np.arange(nh * 4) * 2 + 1) * h) // (nh * 8)
    pixels = a[y[:, None], x].reshape(nh, 4, nw, 4, 3)
    return (pixels.sum(axis=(1, 3), dtype=np.int32) + 8) // 16


def palette(pixels):
    """Weighted median cuts on a 5-bit colour histogram, retaining original RGB means."""
    flat = pixels.reshape(-1, 3)
    codes = (flat // 8) @ np.array([1024, 32, 1])
    keys, index, counts = np.unique(codes, return_inverse=True, return_counts=True)
    colors = np.column_stack([keys // 1024, keys // 32 % 32, keys % 32])
    bins = [np.arange(len(keys))]
    for _ in range(5):
        spread = [np.ptp(colors[b], axis=0) * counts[b].sum() for b in bins]
        i, axis = divmod(int(np.argmax(spread)), 3)
        if spread[i][axis] == 0:
            break
        b = bins.pop(i)
        b = b[np.argsort(colors[b, axis], kind="stable")]
        k = min(
            len(b) - 1,
            int(np.searchsorted(np.cumsum(counts[b]) * 2, counts[b].sum())) + 1,
        )
        bins.extend([b[:k], b[k:]])
    labels = np.empty(len(keys), dtype=int)
    for i, b in enumerate(bins):
        labels[b] = i
    entries = []
    assigned = labels[index]
    for i in range(len(bins)):
        group = flat[assigned == i]
        col = np.floor(group.mean(axis=0) + 0.5).astype(int)
        entries.append(
            {"hex": "#{:02x}{:02x}{:02x}".format(*col), "share": len(group) / len(flat)}
        )
    return sorted(entries, key=lambda e: -e["share"])


def describe(image: Image.Image) -> Features:
    rgb = sample(image)
    r, g, b = rgb.transpose(2, 0, 1)
    y = (54 * r + 183 * g + 19 * b + 128) // 256
    low, high = rgb.min(2), rgb.max(2)
    sat = (high - low) / np.maximum(1, high)
    hist = []

    def add(code, size):
        counts = np.bincount(code.ravel(), minlength=size)
        hist.append(np.sqrt(counts / counts.sum()))

    add((r // 64) * 16 + (g // 64) * 4 + b // 64, 64)
    u = np.clip((r - g + 96) // 24, 0, 7)
    v = np.clip((r + g - 2 * b + 192) // 48, 0, 7)
    add(u * 8 + v, 64)
    add(np.minimum(11, (sat * 12).astype(int)), 12)
    add(y // 16, 16)
    edges = ink = flat = 0.0
    # At each radius encode local range strength and gradient orientation.
    padded = np.pad(y, 4, mode="edge")
    h, w = y.shape
    for d in (1, 2, 4):

        def shift(dy, dx):
            return padded[4 + dy : 4 + dy + h, 4 + dx : 4 + dx + w]

        left, right, up, down = shift(0, -d), shift(0, d), shift(-d, 0), shift(d, 0)
        dx, dy = right - left, down - up
        local = np.stack((y, left, right, up, down))
        span = np.ptp(local, axis=0)
        strength = np.searchsorted([5, 12, 24, 48, 96], span, side="right")
        angle = np.floor(np.arctan2(dy, dx) * 8 / np.pi + 0.5).astype(int) % 8
        add(strength * 8 + angle, 48)
        if d == 1:
            edges = float((span >= 24).mean())
            flat = float((span < 5).mean())
        if d == 2:
            ink = float(
                (
                    (np.maximum(np.minimum(left, right), np.minimum(up, down)) - y)
                    >= 24
                ).mean()
            )

    luminance = y / 255.0
    brightness = float(luminance.mean())
    contrast = float(luminance.std())
    saturation = float(sat.mean())
    warmth = float(((r - b) / 255.0).mean())
    dy = float(luminance[: max(1, h // 3)].mean() - luminance[-max(1, h // 3) :].mean())
    dx = float(
        luminance[:, : max(1, w // 3)].mean() - luminance[:, -max(1, w // 3) :].mean()
    )
    balance = (
        "even"
        if max(abs(dx), abs(dy)) < 0.08
        else ("left" if dx > 0 else "right")
        if abs(dx) > abs(dy)
        else ("top" if dy > 0 else "bottom")
    )
    tone = "light" if brightness >= 0.65 else "dark" if brightness < 0.36 else "mid"
    chroma = (
        "muted" if saturation < 0.22 else "vivid" if saturation >= 0.52 else "moderate"
    )
    temperature = "warm" if warmth > 0.055 else "cool" if warmth < -0.055 else "neutral"
    counts = np.bincount(y.ravel() // 16, minlength=16)
    return Features(
        {
            "width": image.width,
            "height": image.height,
            "palette": palette(rgb),
            "luma": brightness,
            "value": float(high.mean() / 255),
            "saturation": saturation,
            "contrast": contrast,
            "warmth": warmth,
            "histogram": (counts / y.size).tolist(),
            "shadows": float((y < 64).mean()),
            "highlights": float((y >= 192).mean()),
            "light_balance": balance,
            "edge_density": edges,
            "dark_ridges": ink,
            "flat_area": flat,
            "tone": tone,
            "chroma": chroma,
            "temperature": temperature,
            "mood_hints": [
                tone,
                temperature,
                chroma,
                "crisp" if contrast >= 0.22 else "soft",
            ],
            "low_information": bool(
                np.ptp(rgb, axis=(0, 1)).max() < 8 or min(image.size) < 8
            ),
        },
        np.concatenate(hist),
    )
