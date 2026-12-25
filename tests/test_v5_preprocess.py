"""Pillow 13 changes bicubic pass order based on the target dimensions."""

import shutil
import subprocess
from pathlib import Path

import numpy as np
import PIL
import pytest
from PIL import Image

from lse.kaloscope import _full_view, _preprocess

SOURCE = Path(__file__).resolve().parents[1] / "lse/studio/preprocess.js"


@pytest.mark.skipif(
    not shutil.which("node") or int(PIL.__version__.split(".")[0]) != 13,
    reason="browser preprocessing targets the tested Pillow 13 reference and Node",
)
@pytest.mark.parametrize(
    "w,h", [(600, 1200), (600, 1201), (200, 420), (200, 701), (1150, 2600), (1800, 200)]
)
def test_resize_order(w, h):
    image = Image.fromarray(
        np.random.default_rng(43).integers(0, 256, (h, w, 3), dtype=np.uint8)
    )
    script = (
        SOURCE.read_text()
        + """
const fs = require("node:fs")
const pixels = {data:fs.readFileSync(0),width:+process.argv[1],height:+process.argv[2]}
for (const full of [false,true]) {
  process.stdout.write(Buffer.from(prepareKaloscope(pixels, full).buffer))
}
"""
    )
    raw = subprocess.check_output(
        ["node", "-e", script, str(w), str(h)], input=image.convert("RGBA").tobytes()
    )
    actual = np.frombuffer(raw, dtype=np.float32).reshape(2, 1, 3, 448, 448)
    np.testing.assert_array_equal(actual[0], _preprocess(image))
    np.testing.assert_array_equal(actual[1], _full_view(image))
