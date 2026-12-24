"""Train on authorised images. Select the projection and rejection cut on validation only."""

import base64
import json
import time
from hashlib import sha256

import numpy as np
import torch
import torch.nn.functional as F
from torch import nn

from . import __version__, gallery
from .images import read_image
from .vision import SCHEMA, inputs, supported


class StyleEncoder(nn.Module):
    """Multi-scale feature moments plus a learned texture and colour projection."""

    def __init__(self, classes):
        super().__init__()
        stages = []
        channels = 3
        for out in (16, 32, 48, 80):
            stages.append(
                nn.Sequential(
                    nn.Conv2d(channels, out, 3, stride=2, padding=1, bias=False),
                    nn.BatchNorm2d(out),
                    nn.SiLU(),
                    nn.Conv2d(out, out, 3, padding=1, groups=out, bias=False),
                    nn.BatchNorm2d(out),
                    nn.SiLU(),
                )
            )
            channels = out
        self.stages = nn.ModuleList(stages)
        self.texture = nn.Sequential(nn.BatchNorm1d(300), nn.Linear(300, 64), nn.SiLU())
        self.fuse = nn.Sequential(
            nn.BatchNorm1d(416),
            nn.Dropout(0.18),
            nn.Linear(416, 96),
            nn.BatchNorm1d(96),
        )
        self.head = nn.Parameter(torch.empty(classes, 96))
        nn.init.xavier_uniform_(self.head)

    def forward(self, rgb, histogram):
        x = rgb.permute(0, 3, 1, 2) / 127.5 - 1
        values = []
        for stage in self.stages:
            x = stage(x)
            avg = x.mean((2, 3))
            std = ((x - avg[:, :, None, None]).square().mean((2, 3)) + 1e-5).sqrt()
            values.extend((avg, std))
        values.append(self.texture(histogram))
        z = F.normalize(self.fuse(torch.cat(values, dim=1)))
        return z, z @ F.normalize(self.head).T


def contrastive(z, y):
    eye = torch.eye(len(z), dtype=torch.bool, device=z.device)
    same = (y[:, None] == y[None, :]) & ~eye
    logp = F.log_softmax((z @ z.T / 0.12).masked_fill(eye, -1e4), dim=1)
    return -((logp * same).sum(1) / same.sum(1).clamp_min(1)).mean()


def samples(corpus, split):
    pixels, raw, targets = [], [], []
    lookup = {k: i for i, k in enumerate(corpus.labels)}
    for r in corpus.parts[split]:
        feed, v = inputs(read_image(corpus.root / r["file"], r["sha256"])[0])
        if v["low_information"]:
            raise ValueError("uninformative dataset row")
        pixels.append(feed["rgb"][0])
        raw.append(feed["histogram"][0])
        targets.append(lookup.get(r["label"], -1))
    return tuple(torch.from_numpy(np.stack(a)) for a in (pixels, raw, targets))


@torch.no_grad()
def encode(net, data):
    net.eval()
    x, h, _ = data
    return torch.cat([net(a, b)[0] for a, b in zip(x.split(64), h.split(64))]).numpy()


def train(trainset, val, classes, epochs):
    net = StyleEncoder(classes)
    opt = torch.optim.AdamW(net.parameters(), lr=0.003)
    schedule = torch.optim.lr_scheduler.CosineAnnealingLR(opt, epochs)
    x, h, y = trainset
    weights = 1 / torch.bincount(y).float()
    best = -1.0
    for e in range(epochs):
        net.train()
        ids = torch.multinomial(weights[y], len(y), replacement=True)
        for batch in ids.split(48):
            a, b, t = x[batch], h[batch], y[batch]
            # Each image has a second, horizontally reflected view.
            a = torch.cat([a, a.flip(2)])
            b = b.repeat(2, 1)
            t = t.repeat(2)
            z, s = net(a, b)
            loss = F.cross_entropy(13 * s, t) + 0.25 * contrastive(z, t)
            if not torch.isfinite(loss):
                raise ValueError("nonfinite training loss")
            opt.zero_grad()
            loss.backward()
            opt.step()
        schedule.step()
        with torch.no_grad():
            vz = encode(net, val)
            vy = val[2].numpy()
            preds = vz @ F.normalize(net.head).numpy().T
            metric = np.mean(
                [np.mean(preds[vy == i].argmax(1) == i) for i in range(classes)]
            )
            if metric > best:
                best = float(metric)
                state = {k: v.clone() for k, v in net.state_dict().items()}
                epoch = e + 1
    net.load_state_dict(state)
    net.eval()
    return net, epoch


def local_texture(rgb):
    """Directional response distributions at three scales. No pretrained filters."""
    x = rgb.permute(0, 3, 1, 2).mean(1, keepdim=True) / 255.0
    out = []
    for _ in range(3):
        p = x[:, :, 1:-1, 1:-1]
        dx = x[:, :, 1:-1, 2:] - p
        dy = x[:, :, 2:, 1:-1] - p
        lap = (
            x[:, :, 1:-1, :-2]
            + x[:, :, 1:-1, 2:]
            + x[:, :, :-2, 1:-1]
            + x[:, :, 2:, 1:-1]
            - 4 * p
        )
        responses = torch.cat(
            [dx, dy, (dx + dy) * 0.7, (dx - dy) * 0.7, lap * 0.5], 1
        ).abs()
        for scale in (2.0, 8.0, 32.0, 128.0):
            a = (responses * scale).clamp_max(1)
            out.extend(
                [a.mean((2, 3)), (a * p).mean((2, 3)), (a * p.square()).mean((2, 3))]
            )
        x = F.avg_pool2d(x, 2)
        for scale in (2.0, 8.0, 32.0):
            out.append(
                ((x - F.avg_pool2d(x, 3, 1, 1, count_include_pad=False)).abs() * scale)
                .clamp_max(1)
                .mean((2, 3))
            )
    return torch.cat(out, 1)


class Projection(nn.Module):
    def __init__(self, net, mean, scale, mu, sigma, blend, head, works):
        super().__init__()
        self.net = net
        for k, x in (
            ("mean", mean),
            ("scale", scale),
            ("mu", mu),
            ("sigma", sigma),
            ("blend", blend),
            ("head", head),
            ("works", works),
        ):
            self.register_buffer(k, torch.as_tensor(x, dtype=torch.float32))

    def forward(self, rgb, histogram):
        z, _ = self.net(rgb, histogram)
        texture = F.normalize((histogram - self.mean) * self.scale)
        local = F.normalize((local_texture(rgb) - self.mu) / self.sigma)
        descriptor = torch.cat([z, texture, local], dim=1) * self.blend
        similarities = descriptor @ self.works.T
        kernel = similarities + 0.5 * similarities.square()
        return descriptor, kernel @ self.head.T, similarities


def select(net, tr, val):
    x = tr[1].numpy()
    mean = x.mean(0)
    scale = gallery.scale_blocks(x - mean, 0.65)
    y = tr[2].numpy()
    vy = val[2].numpy()
    tz = encode(net, tr)
    vz = encode(net, val)

    def local(data):
        return torch.cat([local_texture(a) for a in data[0].split(32)]).numpy()

    raw = local(tr)
    mu = raw.mean(0)
    sigma = np.maximum(raw.std(0), 1e-4)
    tx = gallery.unit((raw - mu) / sigma)
    vx = gallery.unit((local(val) - mu) / sigma)
    trials = []
    best = None
    counts = np.bincount(y)
    targets = np.eye(len(counts))[y]
    for neural, detail in (
        (0.25, 0.25),
        (0.5, 0.25),
        (0.15, 0.55),
        (0.1, 0.1),
        (0.25, 0.0),
        (0.5, 0.0),
    ):
        blend = np.sqrt(
            np.repeat([neural, 1 - neural - detail, detail], [96, 300, len(mu)])
        )
        a = np.hstack([tz, gallery.unit((x - mean) * scale), tx]) * blend
        b = np.hstack([vz, gallery.unit((val[1].numpy() - mean) * scale), vx]) * blend
        gram = a @ a.T
        sims = b @ a.T
        for reg in (0.1, 0.5, 2.0, 5.0):
            kernel = (
                gram + 0.5 * gram**2 + np.diag(reg * counts[y] * len(counts) / len(y))
            )
            head = np.linalg.solve(kernel, targets).T
            logits = (sims + 0.5 * sims**2) @ head.T
            ranks = np.argsort(-logits, axis=1, kind="stable")
            hits = ranks[:, 0] == vy
            hit5 = (ranks[:, :5] == vy[:, None]).any(1)
            score = float(np.mean([hits[vy == i].mean() for i in np.unique(y)]))
            quality = score + 0.25 * float(
                np.mean([hit5[vy == i].mean() for i in np.unique(y)])
            )
            trial = {
                "neural": neural,
                "detail": detail,
                "ridge": reg,
                "val_macro": score,
                "quality": quality,
            }
            trials.append(trial)
            if best is None or quality > best["quality"]:
                best = trial
                selected = Projection(
                    net, mean, scale, mu, sigma, blend, head, a
                ).eval()
                threshold = gallery.calibrate(
                    logits, sims.max(1), vy, np.zeros(len(vy), bool)
                )
    # Unknown false positives matter more than recall for automatic attribution.
    # Set a floor using held-out artists, before opening any test files.
    with torch.no_grad():
        _, score, sims = selected(*val[:2])
    values = gallery.confidence(score.numpy(), sims.numpy().max(1))
    limit = np.quantile(values[vy < 0], 0.90, method="higher")
    threshold = max(threshold, float(limit) + 1e-6)
    return selected, best, float(threshold), trials


def evaluate(scores, works, y, cut, reference=None):
    order = np.argsort(-scores, axis=1, kind="stable")
    known = y >= 0
    sorted_scores = np.sort(scores, axis=1)
    accepted = (
        (gallery.confidence(scores, works.max(1)) >= cut)
        & (sorted_scores[:, -1] > 0)
        & (sorted_scores[:, -1] - sorted_scores[:, -2] > 1e-7)
    )
    if reference is not None:
        nearest = np.argsort(-works, axis=1, kind="stable")[:, :5]
        accepted &= np.array(
            [
                supported(i, reference[ids].tolist())
                for i, ids in zip(order[:, 0], nearest)
            ]
        )
    return {
        "known": int(known.sum()),
        "unknown": int((~known).sum()),
        "top1": int((order[:, 0] == y).sum()),
        "top5": int((order[:, :5] == y[:, None]).any(1).sum()),
        "accepted_correct": int(((order[:, 0] == y) & accepted).sum()),
        "known_held": int((known & ~accepted).sum()),
        "unknown_accepted": int((~known & accepted).sum()),
    }


def fit(corpus, out, epochs=18):
    import onnxruntime as ort

    if epochs < 1:
        raise ValueError("positive epochs required")
    out.mkdir(parents=True, exist_ok=False)
    torch.set_num_threads(2)
    torch.manual_seed(3701)
    start = time.perf_counter()
    tr, val = samples(corpus, "train"), samples(corpus, "val")
    net, epoch = train(tr, val, len(corpus.labels), epochs)
    model, selected, cut, trials = select(net, tr, val)
    file = out / "vision.onnx"
    with torch.no_grad():
        torch.onnx.export(
            model,
            (tr[0][:1], tr[1][:1]),
            str(file),
            input_names=["rgb", "histogram"],
            output_names=["embedding", "scores", "similarities"],
            opset_version=17,
            dynamo=False,
            dynamic_axes={
                k: {0: "batch"}
                for k in ("rgb", "histogram", "embedding", "scores", "similarities")
            },
        )
    raw = file.read_bytes()
    data = {
        "schema": SCHEMA,
        "dimensions": int(model.blend.numel()),
        "version": __version__,
        "labels": corpus.labels,
        "threshold": cut,
        "domain": corpus.domain,
        "sha256": sha256(raw).hexdigest(),
        "manifest": corpus.id,
        "split": corpus.split_id,
        "works": [
            {
                "id": r["sha256"],
                "artist": r["label"],
                "accession": r.get("accession"),
                "title": r.get("title"),
                "medium": r.get("medium"),
            }
            for r in corpus.parts["train"]
        ],
    }
    training_seconds = time.perf_counter() - start
    test = samples(corpus, "test")
    opts = ort.SessionOptions()
    opts.intra_op_num_threads = 2
    runtime = ort.InferenceSession(
        raw, sess_options=opts, providers=["CPUExecutionProvider"]
    )
    with torch.no_grad():
        pred = tuple(x.numpy() for x in model(*test[:2]))
    actual = runtime.run(None, {"rgb": test[0].numpy(), "histogram": test[1].numpy()})
    errors = [float(np.abs(a - b).max()) for a, b in zip(pred, actual)]
    y = test[2].numpy()
    if (
        not np.isfinite(errors).all()
        or max(errors) > 1e-4
        or not np.array_equal(pred[1].argmax(1), actual[1].argmax(1))
    ):
        raise RuntimeError("ONNX parity failed")
    timings = []
    for x, h in zip(test[0], test[1]):
        t = time.perf_counter()
        runtime.run(None, {"rgb": x.numpy()[None], "histogram": h.numpy()[None]})
        timings.append(1000 * (time.perf_counter() - t))
    with torch.no_grad():
        _, vs, vw = model(*val[:2])
    # Descriptor-only baseline on identical train, validation and test works.
    mean = tr[1].numpy().mean(0)
    scale = gallery.scale_blocks(tr[1].numpy() - mean, 0.65)
    a, b, c = [
        gallery.unit((part[1].numpy() - mean) * scale) for part in (tr, val, test)
    ]
    baseline = gallery.solve(a, tr[2].numpy(), 1.0)
    vc = gallery.confidence(b @ baseline.T, (b @ a.T).max(1))
    oldcut = float(np.quantile(vc[val[2].numpy() < 0], 0.90, method="higher")) + 1e-6
    report = {
        "validation": evaluate(
            vs.numpy(), vw.numpy(), val[2].numpy(), cut, tr[2].numpy()
        ),
        "descriptor_baseline": evaluate(c @ baseline.T, c @ a.T, y, oldcut),
        **corpus.summary(),
        "version": __version__,
        "epochs": epochs,
        "best_epoch": epoch,
        "selection": selected,
        "trials": trials,
        "classes": len(corpus.labels),
        "threshold": cut,
        "test": evaluate(actual[1], actual[2], y, cut, tr[2].numpy()),
        "without_neighbor_check": evaluate(actual[1], actual[2], y, cut),
        "size": len(raw),
        "sha256": data["sha256"],
        "max_errors": errors,
        "train_export_seconds": training_seconds,
        "p50_onnx_ms": float(np.median(timings)),
        "p95_onnx_ms": float(np.percentile(timings, 95)),
    }
    data["onnx"] = base64.b64encode(raw).decode("ascii")
    for name, value in [("vision.json", data), ("report.json", report)]:
        (out / name).write_text(
            json.dumps(value, allow_nan=False, ensure_ascii=False, indent=2),
            encoding="utf8",
        )
    return report
