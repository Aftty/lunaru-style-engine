"""Offline JSON CLI."""

import argparse
import json
import sys
from pathlib import Path

import torch

from .data import Corpus
from .model import analyze, load
from .train import checked_test, metrics, predict, train


def run(args):
    if args.command == "infer":
        return analyze(args.checkpoint, args.image, args.compare, args.embedding)
    corpus = Corpus(args.manifest)
    if args.command == "audit":
        return corpus.summary()
    if args.command == "train":
        return train(corpus, args.checkpoint, args.epochs, args.weights)
    if args.command == "evaluate":
        model, meta = load(args.checkpoint)
        return metrics(*predict(model, checked_test(corpus, meta)), meta["threshold"])
    if args.command == "export":
        from .export import export

        return export(corpus, args.checkpoint, args.output)


def main():
    parser = argparse.ArgumentParser(prog="lse")
    cmds = parser.add_subparsers(required=True, dest="command")
    for name in ["audit", "train", "evaluate", "infer", "export"]:
        sub = cmds.add_parser(name)
        if name != "infer":
            sub.add_argument("manifest", type=Path)
        if name != "audit":
            sub.add_argument("checkpoint", type=Path)
        if name == "train":
            sub.add_argument(
                "--weights",
                type=Path,
                help="approved MobileNetV3 Small weights ledger JSON",
            )
            sub.add_argument("--epochs", type=int, default=20)
        if name == "export":
            sub.add_argument("output", type=Path)
        if name == "infer":
            sub.add_argument("image", type=Path)
            sub.add_argument("--compare", type=Path)
            sub.add_argument("--embedding", action="store_true")
    args = parser.parse_args()
    torch.set_num_threads(2)
    try:
        print(json.dumps(run(args), allow_nan=False, ensure_ascii=False, indent=2))
    except (
        ValueError,
        OSError,
        RuntimeError,
        KeyError,
        TypeError,
        ImportError,
        AssertionError,
    ) as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
