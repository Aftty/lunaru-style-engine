"""Validate the rights ledger and derive deterministic group-disjoint partitions."""

import json
import random
from collections import Counter, defaultdict
from hashlib import sha256
from pathlib import Path

from PIL import Image

from .images import read_image, signature, similar, tensor

CMA_MANIFESTS = {
    "3049d4cb984e133e064c5523bbc19cf0531ce64a652c7803a7d8c01003ddbbc6",
    "361cc7c95bc003b59a3229418d4bc86d3f555449b595dc2e347a83b078108766",
}
FIELDS = ("file", "label", "group", "source", "license", "evidence", "sha256")
ROLES = ("known", "unknown_val", "unknown_test")


def require_rights(row, *, evaluation=False):
    if not isinstance(row, dict):
        raise TypeError("invalid rights record")
    for key in ("source", "license", "evidence", "sha256"):
        value = row.get(key)
        if not isinstance(value, str) or value.strip().lower() in {
            "",
            "unknown",
            "tbd",
            "none",
            "n/a",
            "unverified",
        }:
            raise ValueError(f"missing rights field: {key}")
    if evaluation:
        if (
            row.get("role") not in ("unknown_val", "unknown_test")
            or row.get("evaluation_allowed") is not True
            or row.get("training_allowed") is not False
        ):
            raise ValueError("invalid evaluation approval")
        return
    if row.get("training_allowed") is not True:
        raise ValueError("training approval required")


def resolve(root, name):
    path = (root / name).resolve()
    if Path(name).is_absolute() or not path.is_relative_to(root) or not path.is_file():
        raise ValueError("file outside dataset or missing")
    return path


class Corpus:
    evaluation_roles = frozenset()

    def __init__(self, manifest: Path):
        raw = manifest.read_bytes()
        self.id = sha256(raw).hexdigest()
        doc = json.loads(raw)
        self.root = manifest.resolve().parent
        self.domain = doc["domain"]
        if self.domain not in {"synthetic", "artist"}:
            raise ValueError("invalid domain")
        rows = doc["images"]
        roles = {}
        for r in rows:
            require_rights(
                r,
                evaluation=isinstance(r, dict)
                and r.get("role") in self.evaluation_roles,
            )
            if any(not isinstance(r[k], str) or not r[k].strip() for k in FIELDS):
                raise ValueError("empty image field")
            if (
                r["role"] not in ROLES
                or roles.setdefault(r["label"], r["role"]) != r["role"]
            ):
                raise ValueError("invalid or overlapping artist role")
        self.labels = sorted(k for k, v in roles.items() if v == "known")
        if len(self.labels) < 2 or set(roles.values()) != set(ROLES):
            raise ValueError(
                "need two known labels and separate unknown_val and unknown_test labels"
            )
        base, extra = [], []
        for r in rows:
            flag = r.get("train_only", False)
            if type(flag) is not bool or (flag and r["role"] != "known"):
                raise ValueError("train_only requires a boolean and a known artist")
            (extra if flag else base).append(r)
        # Preserve the original order and RNG stream even when additions are interleaved.
        rows = base + extra
        unique = self._group(rows, len(base))
        self.families = {r["sha256"]: rows[group]["group"] for group, r in unique}
        self.removed = len(rows) - len(unique)
        self.parts = {"train": [], "val": [], "test": []}
        order = doc.get("split_order", self.labels)
        if not isinstance(order, list) or sorted(order) != self.labels:
            raise ValueError("split_order must list each known label once")
        self._split([(i, r) for i, r in unique if not r.get("train_only")], order)
        reserved = {
            self.families[r["sha256"]]
            for key in ("val", "test")
            for r in self.parts[key]
        }
        for row in extra:
            if self.families[row["sha256"]] in reserved:
                raise ValueError("training supplement overlaps a held-out family")
        self.parts["train"].extend(r for _, r in unique if r.get("train_only"))
        split_map = {k: [r["sha256"] for r in part] for k, part in self.parts.items()}
        self.split_id = sha256(
            json.dumps(split_map, sort_keys=True).encode()
        ).hexdigest()

    def _group(self, rows, base_size):
        # Merge transitively, including declared families of edits, before dropping repeats.
        parents = list(range(len(rows)))

        def find(i):
            while parents[i] != i:
                parents[i] = parents[parents[i]]
                i = parents[i]
            return i

        def merge(i, j):
            if rows[i]["label"] != rows[j]["label"]:
                raise ValueError("conflicting labels within a duplicate group")
            left, right = find(i), find(j)
            if i >= base_size:
                if left != right and max(left, right) < base_size:
                    raise ValueError("training supplement bridges original families")
                # Never change an original family root when adding new samples.
                left, right = max(left, right), min(left, right)
            parents[left] = right

        by_group, by_digest, fingerprints = {}, {}, {}
        for i, row in enumerate(rows):
            rgb, digest = read_image(resolve(self.root, row["file"]), row["sha256"])
            merge(i, by_group.setdefault(row["group"], i))
            if digest in by_digest:
                merge(i, by_digest[digest])
                continue
            by_digest[digest] = i
            fp = signature(rgb)
            mirrored = signature(rgb.transpose(Image.Transpose.FLIP_LEFT_RIGHT))
            for j, other in fingerprints.items():
                if similar(fp, other) or similar(mirrored, other):
                    merge(i, j)
            fingerprints[i] = fp
        return [(find(i), rows[i]) for i in fingerprints]

    def _split(self, unique, order):
        groups = defaultdict(lambda: defaultdict(list))
        for group, r in unique:
            if r["role"] == "known":
                groups[r["label"]][group].append(r)
            else:
                self.parts[r["role"].split("_")[1]].append(r)
        rng = random.Random(101)
        for label in order:
            families = list(groups[label].values())
            if len(families) < 3:
                raise ValueError(f"need three independent groups for {label}")
            rng.shuffle(families)
            n = max(1, round(0.2 * len(families)))
            for i, family in enumerate(families):
                split = "val" if i < n else "test" if i < 2 * n else "train"
                self.parts[split].extend(family)

    def summary(self):
        return {
            "manifest_sha256": self.id,
            "split_sha256": self.split_id,
            "domain": self.domain,
            "removed_exact": self.removed,
            "counts": {
                k: dict(Counter(r["role"] for r in rows))
                for k, rows in self.parts.items()
            },
        }

    def dataset(self, split, arch):
        return Samples(self.root, self.parts[split], self.labels, arch)


class Samples:
    def __init__(self, root, rows, labels, arch):
        self.root, self.rows, self.arch = root, rows, arch
        self.indices = {v: i for i, v in enumerate(labels)}

    def __len__(self):
        return len(self.rows)

    def __getitem__(self, i):
        r = self.rows[i]
        return tensor(
            resolve(self.root, r["file"]), self.arch, r["sha256"]
        ), self.indices.get(r["label"], -1)
