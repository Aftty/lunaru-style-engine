"""Create a numeric ONNX Web parity fixture from one approved local image."""

import json
import sys
from pathlib import Path

import numpy as np

from lse.gallery import encode, load_gallery
from lse.images import read_image
from lse.visual import describe

g = load_gallery(Path(sys.argv[1]))
raw = describe(read_image(Path(sys.argv[2]))[0]).vector
z = encode(g, raw)
print(
    json.dumps(
        {
            "features": raw.tolist(),
            "embedding": z.tolist(),
            "scores": (np.asarray(g["head"]) @ z).tolist(),
            "works": (np.asarray(g["vectors"]) @ z).tolist(),
            "artists": (np.asarray(g["centers"]) @ z).tolist(),
        },
        allow_nan=False,
    )
)
