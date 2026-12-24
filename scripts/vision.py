"""Train, evaluate, enrol new approved artist references or run the v3 model offline."""

import argparse
import json
from pathlib import Path

from lse.data import Corpus
from lse.vision import Vision, register, retrieve


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    commands = cli.add_subparsers(required=True, dest="op")
    for key, names in {
        "train": "manifest out",
        "infer": "model image",
        "enrol": "model manifest profiles",
        "search": "model profiles image",
    }.items():
        sub = commands.add_parser(key)
        for name in names.split():
            sub.add_argument(name, type=Path)
        if key == "train":
            sub.add_argument("--epochs", type=int, default=18)
    args = cli.parse_args()
    if args.op == "train":
        from lse.vision_train import fit

        return fit(Corpus(args.manifest), args.out, args.epochs)
    net = Vision(args.model)
    if args.op == "infer":
        return net.analyze(args.image)
    if args.op == "enrol":
        return register(net, Corpus(args.manifest), args.profiles)
    return retrieve(net, args.profiles, args.image)


if __name__ == "__main__":
    print(json.dumps(main(), ensure_ascii=False, allow_nan=False, indent=2))
