"""Compact style encoder with a cosine classifier."""

import json
from hashlib import sha256
from io import BytesIO

import torch
import torch.nn.functional as F
from torch import nn

from . import __version__
from .data import require_rights, resolve
from .images import SIZES, tensor


def approved_weights(manifest):
    meta = json.loads(manifest.read_bytes())
    require_rights(meta)
    data = resolve(manifest.resolve().parent, meta["file"]).read_bytes()
    if sha256(data).hexdigest() != meta["sha256"]:
        raise ValueError("weight digest mismatch")
    return torch.load(BytesIO(data), weights_only=True, map_location="cpu"), meta[
        "sha256"
    ]


class StyleNet(nn.Module):
    def __init__(self, arch, classes):
        super().__init__()
        if arch == "tiny":
            layers = []
            channels = 3
            for out in (16, 32, 64):
                layers.extend(
                    [
                        nn.Conv2d(channels, out, 3, 2, 1, bias=False),
                        nn.BatchNorm2d(out),
                        nn.ReLU(),
                    ]
                )
                channels = out
            self.features = nn.Sequential(*layers)
        elif arch == "mobilenet_v3_small":
            from torchvision.models import mobilenet_v3_small

            self.features = mobilenet_v3_small(weights=None).features.requires_grad_(
                False
            )
            channels = 576
        else:
            raise ValueError("unknown encoder")
        self.project = nn.Linear(2 * channels, 64)
        self.head = nn.Parameter(torch.empty(classes, 64))
        nn.init.xavier_uniform_(self.head)

    def forward(self, x):
        features = self.features(x)
        mean = features.mean((2, 3))
        centered = features - mean[:, :, None, None]
        std = (centered.square().mean((2, 3)) + 1e-5).sqrt()
        z = F.normalize(self.project(torch.cat([mean, std], dim=1)), dim=1)
        return z, F.linear(z, F.normalize(self.head, dim=1)).clamp(-1, 1)


def load(path):
    if not path.is_file():
        raise ValueError("trained checkpoint required")
    try:
        ckpt = torch.load(path, map_location="cpu", weights_only=True)
        meta = ckpt["meta"]
        labels = meta["labels"]
        if (
            len(meta["split_sha256"]) != 64
            or len(meta["manifest_sha256"]) != 64
            or meta["version"]
            not in {
                "0.1.0",
                "2.0.0.dev1",
                "2.0.0.dev2",
                "2.0.0.dev3",
                "2.0.0.dev4",
                "3.0.0a1",
                __version__,
            }
            or meta["epochs"] < 1
            or meta["arch"] not in SIZES
            or meta["domain"] not in ("artist", "synthetic")
            or not isinstance(labels, list)
            or len(set(labels)) != len(labels)
            or len(labels) < 2
            or not -1 <= meta["threshold"] <= 1
            or not all(isinstance(label, str) and label.strip() for label in labels)
        ):
            raise ValueError("invalid metadata")
        model = StyleNet(meta["arch"], len(labels))
        model.load_state_dict(ckpt["state"], strict=True)
        if any(not torch.isfinite(x).all() for x in model.state_dict().values()):
            raise ValueError("nonfinite weights")
        return model.eval(), meta
    except Exception as exc:
        raise ValueError("invalid or incompatible checkpoint") from exc


@torch.inference_mode()
def analyze(path, image, compare=None, include_embedding=False):
    model, meta = load(path)
    images = [image] if compare is None else [image, compare]
    z, s = model(torch.stack([tensor(p, meta["arch"]) for p in images]))
    if (
        not torch.isfinite(s).all()
        or not torch.isfinite(z).all()
        or (z.norm(dim=1) < 0.99).any()
    ):
        raise ValueError("invalid inference output")
    scores, idx = s[0].sort(descending=True)
    accepted = bool(scores[0] >= meta["threshold"])
    result = {
        "engine": __version__,
        "domain": meta["domain"],
        "model_sha256": sha256(path.read_bytes()).hexdigest(),
        "score_type": "cosine_not_authorship_probability",
        "threshold": meta["threshold"],
        "status": "ranked" if accepted else "unknown",
        "max_score": scores[0].item(),
        "candidates": [
            {"label": meta["labels"][i], "score": v.item()}
            for i, v in zip(idx[:5], scores[:5])
        ]
        if accepted
        else [],
    }
    if compare is not None:
        result["style_cosine"] = torch.dot(z[0], z[1]).clamp(-1, 1).item()
    if include_embedding:
        result["embedding"] = z[0].tolist()
    return result
