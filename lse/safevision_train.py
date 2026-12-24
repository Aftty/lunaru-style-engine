"""Lunaru Vision 4. Train a compact illustration encoder and a balanced kernel classifier."""

import base64
import itertools
import json
import time
from hashlib import sha256

import numpy as np
import torch
from torch import nn
from torch.nn import functional as F

from . import __version__, gallery
from .safebooru import HOST
from .safevision import LICENSE, SCHEMA, SafeVision, decisions, fingerprint
from .vision_train import contrastive, local_texture, samples


class InkEncoder(nn.Module):
    """Learn spatial statistics of RGB and local luminance residuals."""

    def __init__(self, classes):
        super().__init__()
        channels = (5, 16, 24, 40)
        self.layers = nn.ModuleList(
            [
                nn.Sequential(
                    nn.Conv2d(c, n, 3, stride=2, padding=1, bias=False),
                    nn.BatchNorm2d(n),
                    nn.SiLU(),
                    nn.Conv2d(n, n, 3, padding=1, groups=n, bias=False),
                    nn.BatchNorm2d(n),
                    nn.SiLU(),
                )
                for c, n in itertools.pairwise(channels)
            ]
        )
        self.project = nn.Sequential(
            nn.BatchNorm1d(160),
            nn.Dropout(0.15),
            nn.Linear(160, 64),
            nn.BatchNorm1d(64),
        )
        self.centers = nn.Parameter(torch.empty(classes, 64))
        nn.init.xavier_uniform_(self.centers)

    def forward(self, rgb):
        x = rgb.permute(0, 3, 1, 2) / 127.5 - 1
        y = x.mean(1, keepdim=True)
        x = torch.cat(
            [x]
            + [
                (y - F.avg_pool2d(y, k, 1, k // 2, count_include_pad=False)) * 3
                for k in (3, 7)
            ],
            1,
        )
        features = []
        for layer in self.layers:
            x = layer(x)
            avg = x.mean((2, 3))
            std = ((x - avg[:, :, None, None]).square().mean((2, 3)) + 1e-5).sqrt()
            features.extend([avg, std])
        return F.normalize(self.project(torch.cat(features, 1)))


def optimize(tr, val, n, epochs):
    net = InkEncoder(n)
    optimizer = torch.optim.AdamW(net.parameters(), lr=0.003)
    schedule = torch.optim.lr_scheduler.CosineAnnealingLR(optimizer, epochs)
    rgb, _, y = tr
    valid = val[2] >= 0
    weight = 1 / torch.bincount(y).float()
    best = None
    for epoch in range(1, epochs + 1):
        net.train()
        ids = torch.multinomial(weight[y], max(48, len(y)), replacement=True)
        for idx in ids.split(24):
            a = rgb[idx]
            # Independently vary brightness and local contrast on the reflected view.
            b = (
                (a.flip(2) - 128) * (0.85 + torch.rand(len(a), 1, 1, 1) * 0.30)
                + 116
                + torch.rand(len(a), 1, 1, 1) * 24
            )
            z = net(torch.cat([a, b.clamp(0, 255)]))
            target = y[idx].repeat(2)
            logits = z @ F.normalize(net.centers).T
            loss = F.cross_entropy(10 * logits, target) + 0.3 * contrastive(z, target)
            if not torch.isfinite(loss):
                raise ValueError("nonfinite training loss")
            optimizer.zero_grad()
            loss.backward()
            optimizer.step()
        schedule.step()
        net.eval()
        with torch.no_grad():
            q = net(val[0][valid])
            same = val[2][valid, None] == torch.arange(n)
            pred = q @ F.normalize(net.centers).T
            quality = float(((pred * same).sum(0) / same.sum(0)).mean())
            if best is None or quality > best[0]:
                best = (
                    quality,
                    epoch,
                    {k: v.clone() for k, v in net.state_dict().items()},
                )
    net.load_state_dict(best[2])
    return net.eval(), best[1]


class Head(nn.Module):
    def __init__(self, net, tr, n):
        super().__init__()
        self.net = net
        x, h, y = tr
        raw = local_texture(x)
        self.register_buffer("mu", raw.mean(0))
        self.register_buffer("scale", raw.std(0).clamp_min(0.005))
        self.register_buffer("avg", h.mean(0))
        scales = gallery.scale_blocks((h - self.avg).numpy(), 0.65)
        self.register_buffer("weights", torch.tensor(scales, dtype=torch.float32))
        refs = self.embed(x, h)
        gram = refs @ refs.T
        penalty = torch.bincount(y)[y].float() * n / len(y)
        kernel = gram + 0.5 * gram.square() + torch.diag(penalty * 0.5)
        head = torch.linalg.solve(kernel, F.one_hot(y, n).float())
        self.register_buffer("refs", refs)
        self.register_buffer("head", head)

    def embed(self, x, h):
        z = F.normalize(self.net(x) + self.net(x.flip(2)))
        t = F.normalize((local_texture(x) - self.mu) / self.scale)
        v = F.normalize((h - self.avg) * self.weights)
        return F.normalize(torch.cat([z, t, v], 1))

    def forward(self, rgb, histogram):
        z = self.embed(rgb, histogram)
        d = z @ self.refs.T
        return z, (d + 0.5 * d.square()) @ self.head, d


def calibrate(head, ref, val_scores, val_sims, vy):
    """Bound each winner by its own train-neighbor support and validation impostors."""
    gram = (head.refs @ head.refs.T).numpy()
    scores = (gram + 0.5 * gram**2) @ head.head.numpy()
    # Exclude a reference's self-similarity, not its label in the learned head.
    np.fill_diagonal(gram, -np.inf)
    winner, metric, _ = decisions(scores, gram, ref, -np.inf)
    choices, values, _ = decisions(val_scores, val_sims, ref, -np.inf)
    cuts = []
    for i in range(scores.shape[1]):
        positive = metric[(ref == i) & (winner[:, 0] == i)]
        floor = float(np.quantile(positive, 0.10)) if positive.size else 0.0
        negatives = values[(vy != i) & (choices[:, 0] == i)]
        cuts.append(max(floor, float(negatives.max(initial=0)) + 1e-5))
    return cuts


def metrics(scores, sims, ref, y, threshold, labels):
    order, _metric, accept = decisions(scores, sims, ref, threshold)
    known = y >= 0
    correct = order[:, 0] == y
    return {
        "known": int(known.sum()),
        "top1": int(correct.sum()),
        "top5": int((order[:, :5] == y[:, None]).any(1).sum())
        if len(labels) > 5
        else None,
        "shown_correct": int((correct & accept).sum()),
        "shown_wrong": int((~correct & accept & known).sum()),
        "known_held": int((known & ~accept).sum()),
        "unknown": int((~known).sum()),
        "false_accepts": int((~known & accept).sum()),
        "per_artist": {
            label: {
                "n": int((y == i).sum()),
                "top1": int((correct & (y == i)).sum()),
                "shown_correct": int((correct & accept & (y == i)).sum()),
            }
            for i, label in enumerate(labels)
        },
    }


def fit(corpus, out, epochs=40):
    import onnx

    if epochs < 1:
        raise ValueError("positive epochs required")
    out.mkdir(parents=True, exist_ok=False)
    start = time.perf_counter()
    torch.set_num_threads(2)
    torch.manual_seed(4017)
    tr, val = samples(corpus, "train"), samples(corpus, "val")
    n = len(corpus.labels)
    ref = tr[2].numpy()
    net, epoch = optimize(tr, val, n, epochs)
    with torch.no_grad():
        head = Head(net, tr, n).eval()
        _, s, d = [a.numpy() for a in head(*val[:2])]
        vy = val[2].numpy()
        cut = calibrate(head, ref, s, d, vy)
        val_metrics = metrics(s, d, ref, vy, cut, corpus.labels)
        info = {
            "schema": SCHEMA,
            "version": __version__,
            "source": HOST + "/tags",
            "license": LICENSE,
            "labels": corpus.labels,
            "artists": corpus.artists,
            "threshold": max(cut),
            "thresholds": cut,
            "manifest": corpus.id,
            "split": corpus.split_id,
            "dimensions": head.refs.shape[1],
            "works": [
                {
                    "id": r["sha256"],
                    "artist": r["label"],
                    "tag_id": r["tag_id"],
                    "title": r["title"],
                    "post": r["safebooru"]["source"],
                    "source": r["source"],
                    "author": r["author"],
                    "license": r["license"],
                }
                for r in corpus.parts["train"]
            ],
        }
        info["fingerprint"] = fingerprint(info)
        graph = out / "vision4.onnx"
        names = ["rgb", "histogram", "embedding", "scores", "similarities"]
        torch.onnx.export(
            head,
            (tr[0][:1], tr[1][:1]),
            str(graph),
            input_names=names[:2],
            output_names=names[2:],
            opset_version=17,
            dynamo=False,
            dynamic_axes={k: {0: "batch"} for k in names},
        )
        doc = onnx.load(graph)
        onnx.helper.set_model_props(
            doc,
            {
                "lse.fingerprint": info["fingerprint"],
                "license": LICENSE,
                "artist_tags": json.dumps(corpus.ids, sort_keys=True),
                "thresholds": json.dumps(cut),
                "labels": json.dumps(corpus.labels),
                "credits": "See V4-CREDITS.md. Features and learned weights derived from licensed illustrations.",
            },
        )
        onnx.checker.check_model(doc)
        onnx.save(doc, graph)
        raw = graph.read_bytes()
        info.update(sha256=sha256(raw).hexdigest(), onnx=base64.b64encode(raw).decode())
        bundle = out / "vision4.json"
        bundle.write_text(
            json.dumps(info, ensure_ascii=False, allow_nan=False, indent=2)
        )
        fit_time = time.perf_counter() - start
        model = SafeVision(bundle)
        test = samples(corpus, "test")
        x, h, y = [t.numpy() for t in test]
        expected = [a.numpy() for a in head(*test[:2])]
        actual = model.session.run(None, {"rgb": x, "histogram": h})
        errors = [
            float(abs(a - b).max()) for a, b in zip(expected, actual, strict=True)
        ]
        tmetrics = metrics(*actual[1:], ref, y, cut, corpus.labels)
        if (
            not np.isfinite(errors).all()
            or max(errors) > 1e-4
            or not np.array_equal(actual[1].argmax(1), expected[1].argmax(1))
            or not np.array_equal(
                decisions(*actual[1:], ref, cut)[2],
                decisions(*expected[1:], ref, cut)[2],
            )
        ):
            raise RuntimeError("ONNX parity failed")
        times = []
        for i in range(100):
            j = i % len(y)
            t = time.perf_counter()
            model.predict({"rgb": x[j : j + 1], "histogram": h[j : j + 1]})
            times.append((time.perf_counter() - t) * 1000)
        # Same split and tags, using visual histograms alone.
        base = gallery.unit(h) @ gallery.unit(tr[1].numpy()).T
        base_scores = base @ np.eye(n)[ref] / np.bincount(ref)
        summary = {
            **corpus.summary(),
            "labels": corpus.ids,
            "epochs": epochs,
            "selected_epoch": epoch,
            "training_and_export_s": fit_time,
            "onnx_bytes": len(raw),
            "sha256": info["sha256"],
            "dimensions": info["dimensions"],
            "threshold": cut,
            "validation": val_metrics,
            "test": tmetrics,
            "histogram_mean_similarity_top1": int((base_scores.argmax(1) == y).sum()),
            "onnx_max_errors": errors,
            "cpu_graph_ms_p50_p95": np.percentile(times, [50, 95]).tolist(),
        }
        (out / "report.json").write_text(
            json.dumps(summary, allow_nan=False, indent=2) + "\n"
        )
        return summary
