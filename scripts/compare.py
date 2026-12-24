"""Compare two galleries only after checking identical held-out labels and bytes."""

import argparse
import json
from hashlib import sha256
from pathlib import Path

import numpy as np

from lse import gallery
from lse.data import Corpus


def held_out(corpus):
    return {
        key: [
            (r["sha256"], r["label"], r["role"], corpus.families[r["sha256"]])
            for r in corpus.parts[key]
        ]
        for key in ("val", "test")
    }


def compare(before, old, after, new):
    held = held_out(before)
    if before.labels != after.labels or held != held_out(after):
        raise ValueError("labels or held-out partitions changed")
    for c, g in [(before, old), (after, new)]:
        gallery.check_corpus(g, c)
    raw, y, blanks = gallery.samples(before, "test")
    known = y >= 0

    def score(g):
        x = gallery.encode(g, raw)
        s = x @ np.asarray(g["head"]).T
        order = np.argsort(-s, axis=1, kind="stable")
        nearest = (x @ np.asarray(g["vectors"]).T).max(axis=1)
        accepted = np.array(
            [
                gallery.decide(row, n, g["threshold"], b) is None
                for row, n, b in zip(s, nearest, blanks, strict=True)
            ]
        )
        hit = order[:, 0] == y
        stats = {
            "manifest_sha256": g["manifest_sha256"],
            "train_count": len(g["works"]),
            "top1_correct": int(hit.sum()),
            "top5_correct": int((order[:, :5] == y[:, None]).any(1).sum())
            if len(g["labels"]) >= 5
            else None,
            "known_accepted_correct": int(sum(known & accepted & hit)),
            "known_accepted_wrong": int(sum(known & accepted & ~hit)),
            "known_rejected": int(sum(known & ~accepted)),
            "unknown_rejected": int(sum(~known & ~accepted)),
            "by_label": {
                label: {"correct": int(hit[y == i].sum()), "count": int(sum(y == i))}
                for i, label in enumerate(g["labels"])
            },
        }
        return stats, hit

    a, prior = score(old)
    b, later = score(new)
    return {
        "held_out_sha256": sha256(
            json.dumps(held, sort_keys=True).encode()
        ).hexdigest(),
        "known": int(known.sum()),
        "unknown": int((~known).sum()),
        "before": a,
        "after": b,
        "wrong_to_correct": int(sum(~prior & later)),
        "correct_to_wrong": int(sum(prior & ~later)),
    }


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    for key in ("old_manifest", "old_gallery", "new_manifest", "new_gallery"):
        cli.add_argument(key, type=Path)
    args = cli.parse_args()
    print(
        json.dumps(
            compare(
                Corpus(args.old_manifest),
                gallery.load_gallery(args.old_gallery),
                Corpus(args.new_manifest),
                gallery.load_gallery(args.new_gallery),
            ),
            indent=2,
            ensure_ascii=False,
        )
    )
