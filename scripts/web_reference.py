"""Produce a numeric test vector for the headless browser. No image data."""

import json
import sys
from pathlib import Path

import torch

from lse.images import SIZES
from lse.model import load

model, meta = load(Path(sys.argv[1]))
size = SIZES[meta["arch"]]
x = (torch.arange(3 * size * size, dtype=torch.float32) % 257 - 128) / 64
with torch.inference_mode():
    z, s = model(x.view(1, 3, size, size))
print(json.dumps({"size": size, "embedding": z[0].tolist(), "scores": s[0].tolist()}))
