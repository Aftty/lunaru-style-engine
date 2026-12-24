"""Train and run Lunaru Vision 4 with Safebooru artist tags."""

import argparse
import json
from pathlib import Path

from lse.safevision import Illustrations, SafeVision


def main():
    p = argparse.ArgumentParser(description=__doc__)
    commands = p.add_subparsers(dest="command", required=True)
    fit = commands.add_parser("train")
    fit.add_argument("manifest", type=Path)
    fit.add_argument("out", type=Path)
    fit.add_argument("--epochs", type=int, default=40)
    run = commands.add_parser("infer")
    run.add_argument("model", type=Path)
    run.add_argument("image", type=Path)
    args = p.parse_args()
    if args.command == "train":
        from lse.safevision_train import fit

        return fit(Illustrations(args.manifest), args.out, args.epochs)
    return SafeVision(args.model).analyze(args.image)


if __name__ == "__main__":
    print(json.dumps(main(), ensure_ascii=False, allow_nan=False, indent=2))
