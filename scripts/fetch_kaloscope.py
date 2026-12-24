"""Fetch Kaloscope v2.0 metadata or opt into a local research inference model."""

import argparse
import hashlib
import json
import sys
from http.client import HTTPException
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.request import Request, urlopen

from lse.kaloscope import MAPPING_SHA256, MODEL_SHA256

REVISION = "9943edc1c2baaa6b496e1e71be8f161cb7be8252"
REPO = "https://huggingface.co/DraconicDragon/Kaloscope-onnx"
ROOT = f"{REPO}/resolve/{REVISION}/v2.0"
MAPPING = ("mapping.csv", "class_mapping.csv", 750_182, MAPPING_SHA256)
MODEL = ("kaloscope.onnx", "kaloscope_2-0.onnx", 733_886_867, MODEL_SHA256)
NOTICE = (
    "Local research inference. The repository card lists Apache-2.0. "
    "This does not establish training rights for individual artworks."
)


def _verified(path, size, digest):
    if path.is_symlink() or not path.is_file() or path.stat().st_size != size:
        return False
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest() == digest


def _fetch(directory, spec):
    name, remote, size, digest = spec
    target = directory / name
    url = f"{ROOT}/{remote}"
    print(f"{url} ({size:,} bytes)", file=sys.stderr, flush=True)
    info = {"file": name, "source": url, "bytes": size, "sha256": digest}
    if target.exists() or target.is_symlink():
        if not _verified(target, size, digest):
            raise FileExistsError(
                f"refusing to overwrite {target}, expected a verified regular file"
            )
        return {**info, "status": "verified_existing"}
    request = Request(
        url,
        headers={
            "User-Agent": "LunaruStyleEngine/2.0 (https://github.com/Aftty/lunaru-style-engine)"
        },
    )
    with TemporaryDirectory(dir=directory, prefix=f".{name}.", suffix=".part") as work:
        temporary = Path(work) / name
        with temporary.open("xb") as partial, urlopen(request, timeout=90) as source:
            result = hashlib.sha256()
            total = 0
            while chunk := source.read(1024 * 1024):
                total += len(chunk)
                if total > size:
                    raise ValueError(f"{name} exceeds pinned size")
                result.update(chunk)
                partial.write(chunk)
        if total != size or result.hexdigest() != digest:
            raise ValueError(f"{name} size or SHA-256 mismatch")
        # Publish atomically only if the name is still free.
        target.hardlink_to(temporary)
    return {**info, "status": "downloaded"}


def fetch(directory: Path, with_model=False):
    print(NOTICE, file=sys.stderr)
    directory.mkdir(parents=True, exist_ok=True)
    specs = (MAPPING, MODEL) if with_model else (MAPPING,)
    return {
        "revision": REVISION,
        "notice": NOTICE,
        "files": [_fetch(directory, spec) for spec in specs],
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, epilog=NOTICE)
    parser.add_argument(
        "directory", type=Path, help="destination for mapping.csv (750,182 bytes)"
    )
    parser.add_argument(
        "--with-model",
        action="store_true",
        help="also fetch kaloscope.onnx (733,886,867 bytes)",
    )
    args = parser.parse_args()
    try:
        print(json.dumps(fetch(args.directory, args.with_model), indent=2))
    except (OSError, ValueError, HTTPException) as exc:
        parser.exit(1, f"Kaloscope download failed: {exc}\n")
