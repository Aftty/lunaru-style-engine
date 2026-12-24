"""Train only on train rows, fit rejection only on validation rows."""

import torch
from torch.nn import functional as F
from torch.utils.data import DataLoader

from . import __version__
from .model import StyleNet, approved_weights


@torch.no_grad()
def predict(model, data):
    model.eval()
    batches = [(*model(x), y) for x, y in DataLoader(data, batch_size=32)]
    return tuple(torch.cat(column) for column in zip(*batches))


def calibrate(scores, y):
    peaks = scores.max(1).values
    known = peaks[y >= 0].sort().values
    other = peaks[y < 0].sort().values
    if not len(other) or not len(known):
        raise ValueError("both known and unknown validation rows required")
    points = torch.unique(peaks)
    cuts = torch.cat([points[:1], (points[:-1] + points[1:]) / 2])
    balance = (
        1
        - torch.searchsorted(known, cuts) / len(known)
        + torch.searchsorted(other, cuts) / len(other)
    )
    return cuts[balance.argmax()].item()


def train(corpus, path, epochs=20, weights=None):
    if epochs < 1:
        raise ValueError("positive epochs required")
    torch.manual_seed(41)
    arch = "tiny" if weights is None else "mobilenet_v3_small"
    model = StyleNet(arch, len(corpus.labels))
    base_id = None
    if weights is not None:
        from torchvision.models import mobilenet_v3_small

        state, base_id = approved_weights(weights)
        base = mobilenet_v3_small(weights=None)
        base.load_state_dict(state, strict=True)
        model.features = base.features.requires_grad_(False)
    data = corpus.dataset("train", arch)
    counts = torch.bincount(torch.tensor([data.indices[r["label"]] for r in data.rows]))
    class_weights = len(data) / (len(counts) * counts.float())
    optimizer = torch.optim.AdamW(model.parameters(), lr=0.003)
    batches = DataLoader(data, batch_size=18, shuffle=True)
    model.train()
    if weights is not None:
        model.features.eval()
    for _ in range(epochs):
        for x, y in batches:
            optimizer.zero_grad()
            _, scores = model(x)
            loss = F.cross_entropy(scores * 14, y, weight=class_weights)
            if not torch.isfinite(loss):
                raise ValueError("nonfinite loss")
            loss.backward()
            optimizer.step()
    _, scores, y = predict(model, corpus.dataset("val", arch))
    meta = dict(
        version=__version__,
        labels=corpus.labels,
        arch=arch,
        epochs=epochs,
        base_sha256=base_id,
        threshold=calibrate(scores, y),
        **corpus.summary(),
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("xb") as stream:
        torch.save({"meta": meta, "state": model.state_dict()}, stream)
    return meta


def metrics(z, s, y, threshold):
    known = y >= 0
    ranks = s[known].argsort(descending=True)
    match = ranks == y[known, None]
    accept = s.max(1).values >= threshold

    def rate(mask):
        return mask.float().mean().item() if mask.numel() else None

    # Mean pairwise cosine via sums, without constructing a quadratic matrix.
    vectors = z[known].double()
    grouped = torch.zeros(s.shape[1], vectors.shape[1], dtype=torch.double)
    grouped.index_add_(0, y[known], vectors)
    counts = torch.bincount(y[known]).double()
    same_n = int((counts.square() - counts).sum())
    diff_n = len(vectors) * (len(vectors) - 1) - same_n
    same = float(grouped.square().sum() - vectors.square().sum())
    diff = float(vectors.sum(0).square().sum() - grouped.square().sum())
    return {
        "known": int(known.sum()),
        "unknown": int((~known).sum()),
        "top1": rate(match[:, 0]),
        "top5": rate(match[:, :5].any(1)) if s.shape[1] >= 5 else None,
        "known_rejection": rate(~accept[known]),
        "unknown_rejection": rate(~accept[~known]),
        "accepted_correct_rate": rate(accept[known] & match[:, 0]),
        "same_mean_cosine": same / same_n if same_n else None,
        "different_mean_cosine": diff / diff_n if diff_n else None,
    }


def checked_test(corpus, meta):
    if (
        corpus.id != meta["manifest_sha256"]
        or corpus.split_id != meta["split_sha256"]
        or corpus.labels != meta["labels"]
    ):
        raise ValueError("checkpoint and dataset mismatch")
    return corpus.dataset("test", meta["arch"])
