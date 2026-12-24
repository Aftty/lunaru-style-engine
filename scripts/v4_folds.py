"""Five-fold sensitivity check. Hold out every registered work exactly once."""

import argparse
import json
import random
from collections import defaultdict
from pathlib import Path

import numpy as np
import torch

from lse.gallery import unit
from lse.safevision import Illustrations
from lse.safevision_train import Head, calibrate, metrics, optimize
from lse.vision_train import samples


def buckets(corpus, n=5):
    groups = defaultdict(lambda: defaultdict(list))
    others = []
    for k, part in enumerate(corpus.parts.values()):
        for row in part:
            if row["role"] == "known":
                groups[row["label"]][corpus.families[row["sha256"]]].append(row)
            elif k == 1:
                others.append(row)
    folds = [[] for _ in range(n)]
    rng = random.Random(4017)
    for name in corpus.labels:
        source = list(groups[name].values())
        if len(source) < n:
            raise ValueError("insufficient independent groups")
        rng.shuffle(source)
        for i, g in enumerate(source):
            folds[i % n].extend(g)
    return folds, others


def cross_validate(corpus):
    torch.set_num_threads(2)
    folds, unknown = buckets(corpus)
    all_rows = [row for fold in folds for row in fold] + unknown
    # Decode exactly once. Normalisation and model fitting are fold-local.
    corpus.parts["combined"] = all_rows
    try:
        tensors = samples(corpus, "combined")
    finally:
        del corpus.parts["combined"]

    def data(rows):
        indices = [all_rows.index(r) for r in rows]
        return tuple(x[indices] for x in tensors)

    out = []
    for i, held in enumerate(folds):
        torch.manual_seed(4017)
        valid = (i + 1) % len(folds)
        train = data([r for k, f in enumerate(folds) if k not in (i, valid) for r in f])
        val = data(folds[valid] + unknown)
        test = data(held)
        ref = train[2].numpy()
        net, selected = optimize(train, val, len(corpus.labels), 40)
        with torch.no_grad():
            head = Head(net, train, len(corpus.labels)).eval()
            _, s, d = [a.numpy() for a in head(*val[:2])]
            cut = calibrate(head, ref, s, d, val[2].numpy())
            _, scores, sims = [a.numpy() for a in head(*test[:2])]
            y = test[2].numpy()
            row = metrics(scores, sims, ref, y, cut, corpus.labels)
            sim = unit(test[1].numpy()) @ unit(train[1].numpy()).T
            baseline = sim @ np.eye(len(corpus.labels))[ref] / np.bincount(ref)
            row.update(
                epoch=selected,
                baseline_top1=int((baseline.argmax(1) == y).sum()),
                test_ids=[r["sha256"] for r in held],
            )
            out.append(row)
    return {
        "manifest": corpus.id,
        "totals": {
            key: sum(f[key] for f in out)
            for key in (
                "known",
                "top1",
                "known_held",
                "shown_correct",
                "shown_wrong",
                "baseline_top1",
            )
        },
        "folds": out,
    }


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("manifest", type=Path)
    print(
        json.dumps(cross_validate(Illustrations(cli.parse_args().manifest)), indent=2)
    )
