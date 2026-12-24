"""Offline JSON CLI."""

import argparse
import json
import sys
from pathlib import Path

from . import __version__, gallery
from .data import Corpus
from .images import read_image
from .visual import describe


def run(args):
    if args.command == "v4":
        from .safevision import SafeVision

        return SafeVision(args.model).analyze(args.image)
    if args.command in ("danbooru", "safebooru"):
        from . import artist, safebooru
        from .safebooru import analyze, registry

        return analyze(
            args.image,
            registry(
                args.tags, artist.HOST if args.command == "danbooru" else safebooru.HOST
            ),
            args.models,
            args.limit,
            args.min_score,
            agreement_only=getattr(args, "agreement_only", False),
        )
    if args.command == "describe":
        return {
            "engine": __version__,
            "visual": describe(read_image(args.image)[0]).report,
        }
    if args.command in ("train", "evaluate", "infer", "export", "export-gallery"):
        import torch

        torch.set_num_threads(2)
    if args.command == "export-gallery":
        from .export import export_gallery

        return export_gallery(gallery.load_gallery(args.gallery), args.output)
    if args.command == "match":
        return gallery.match(
            gallery.load_gallery(args.gallery), args.image, args.limit, args.compare
        )
    if args.command == "infer":
        from .model import analyze

        return analyze(args.checkpoint, args.image, args.compare, args.embedding)
    corpus = Corpus(args.manifest)
    if args.command == "fit":
        g = gallery.fit(corpus)
        gallery.save(g, args.gallery)
        return {
            **corpus.summary(),
            "selected": g["selected"],
            "threshold": g["threshold"],
        }
    if args.command == "score":
        return gallery.evaluate(gallery.load_gallery(args.gallery), corpus, args.split)
    if args.command == "studio":
        from .bundle import build

        return build(
            corpus,
            gallery.load_gallery(args.gallery),
            args.output,
            args.sample,
            args.thumbnails,
        )
    if args.command == "audit":
        return corpus.summary()
    if args.command == "train":
        from .train import train

        return train(corpus, args.checkpoint, args.epochs, args.weights)
    if args.command == "evaluate":
        from .model import load
        from .train import checked_test, metrics, predict

        model, meta = load(args.checkpoint)
        return metrics(*predict(model, checked_test(corpus, meta)), meta["threshold"])
    if args.command == "export":
        from .export import export

        return export(corpus, args.checkpoint, args.output)


def main():
    parser = argparse.ArgumentParser(prog="lse")
    cmds = parser.add_subparsers(required=True, dest="command")
    sub = cmds.add_parser("v4", help="run the independent Safebooru artist model")
    sub.add_argument("model", type=Path)
    sub.add_argument("image", type=Path)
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
    parser.add_argument("--version", action="version", version=__version__)
    cmds.add_parser(
        "describe", help="measure image colour, light and texture"
    ).add_argument("image", type=Path)
    sub = cmds.add_parser(
        "export-gallery", help="export descriptor projection and retrieval to ONNX"
    )
    sub.add_argument("gallery", type=Path)
    sub.add_argument("output", type=Path)
    for site in ("danbooru", "safebooru"):
        sub = cmds.add_parser(site, help=f"Rank {site} artist tags locally")
        sub.add_argument("tags", type=Path)
        sub.add_argument("image", type=Path)
        sub.add_argument(
            "--models",
            type=Path,
            help="directory with pinned Kaloscope 2.0 files for research",
        )
        sub.add_argument("--limit", type=int, default=5)
        sub.add_argument("--min-score", type=float, default=0.05)
        if site == "danbooru":
            sub.add_argument("--agreement-only", action="store_true")
    sub = cmds.add_parser("match", help="rank similar works and artist candidates")
    sub.add_argument("gallery", type=Path)
    sub.add_argument("image", type=Path)
    sub.add_argument("--limit", type=int, default=6)
    sub.add_argument("--compare", type=Path)
    for name, help_text in [
        ("fit", "learn a train-only style gallery"),
        ("score", "evaluate gallery on a held-out split"),
        ("studio", "bundle an offline HTML analysis tool"),
    ]:
        sub = cmds.add_parser(name, help=help_text)
        sub.add_argument("manifest", type=Path)
        sub.add_argument("gallery", type=Path)
        if name == "score":
            sub.add_argument("--split", choices=["val", "test"], default="test")
        if name == "studio":
            sub.add_argument("output", type=Path)
            sub.add_argument("--sample", type=Path, action="append", default=[])
            sub.add_argument(
                "--thumbnails",
                action="store_true",
                help="include small local copies of training images",
            )
    args = parser.parse_args()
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
