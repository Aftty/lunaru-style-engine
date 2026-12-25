"""Rank Danbooru artist tags locally. Requires a released ONNX file, snapshot and CSV."""

import argparse
import json
from pathlib import Path

from lse.v5 import MODES, Vision5


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("model", "snapshot", "mapping", "image"):
        parser.add_argument(arg, type=Path)
    parser.add_argument("--mode", choices=MODES, default="fast")
    parser.add_argument("--limit", type=int, default=5)
    parser.add_argument("--min-score", type=float, default=0.0)
    args = parser.parse_args()
    try:
        model = Vision5(args.model, args.snapshot, args.mapping)
        result = model.analyze(args.image, args.mode, args.limit, args.min_score)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    print(json.dumps(result, ensure_ascii=False, allow_nan=False, indent=2))


if __name__ == "__main__":
    main()
