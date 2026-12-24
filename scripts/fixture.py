"""Generate original labelled geometric textures. No downloaded assets."""

import json
import random
import sys
from hashlib import sha256
from pathlib import Path

from PIL import Image, ImageDraw


def generate(root: Path, count=30):
    root.mkdir(exist_ok=False, parents=True)
    rng = random.Random(83)
    records = []
    for kind, name in enumerate(
        ("dots", "rings", "bars", "slashes", "tiles", "checks", "triangles", "waves")
    ):
        role = "known" if kind < 6 else ("unknown_val" if kind == 6 else "unknown_test")
        for i in range(count if kind < 6 else max(5, count // 2)):
            bg = tuple(rng.randint(210, 255) for _ in range(3))
            ink = tuple(rng.randint(10, 105) for _ in range(3))
            im = Image.new("RGB", (128, 128), bg)
            d = ImageDraw.Draw(im)
            step = rng.randint(15, 25)
            w = rng.randint(3, 6)
            for x in range(rng.randrange(-step, 0), 128, step):
                for y in range(rng.randrange(-step, 0), 128, step):
                    r = rng.randint(7, 14)
                    box = (x, y, x + r, y + r)
                    if kind == 0:
                        d.ellipse(box, fill=ink)
                    elif kind == 1:
                        d.ellipse(box, outline=ink, width=2)
                    elif kind == 2:
                        d.line((x, y, x, y + step), ink, w)
                    elif kind == 3:
                        d.line((x, y + step, x + step, y), ink, w)
                    elif kind == 4:
                        d.rectangle(box, outline=ink, width=2)
                    elif kind == 5:
                        d.line((x, y, x, y + step), ink, w)
                        d.line((x, y, x + step, y), ink, w)
                    elif kind == 6:
                        d.polygon([(x, y), (x + r, y), (x + r // 2, y + r)], fill=ink)
                    else:
                        d.arc((x, y, x + step, y + step), 0, 180, ink, w)
            path = root / f"{name}-{i:03}.png"
            im.save(path)
            records.append(
                {
                    "file": path.name,
                    "sha256": sha256(path.read_bytes()).hexdigest(),
                    "label": name,
                    "group": path.stem,
                    "role": role,
                    "license": "MIT",
                    "training_allowed": True,
                    "source": "local:scripts/fixture.py",
                    "evidence": "Original procedural shapes, see DATASET.md",
                }
            )
    (root / "manifest.json").write_text(
        json.dumps({"domain": "synthetic", "images": records}, indent=2)
    )


if __name__ == "__main__":
    generate(Path(sys.argv[1]))
