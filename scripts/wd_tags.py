"""Optional WD ViT v3 tag suggestions. Offline unless --fetch is explicitly given."""

import argparse
import csv
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.request import Request, urlopen

import numpy as np
from PIL import Image

from lse.images import read_image

REPO = "SmilingWolf/wd-vit-tagger-v3"
REVISION = "7f6b584d0bd3f55c4531f14ba3d4761b2bccdc0f"
ROOT = f"https://huggingface.co/{REPO}/resolve/{REVISION}"
FILES = {
    "selected_tags.csv": (
        308468,
        "298633d94d0031d2081c0893f29c82eab7f0df00b08483ba8f29d1e979441217",
    ),
    "model.onnx": (
        378536310,
        "35f23693620b668f4d53fd3c62bf65e40af739bc52c7eb0fbc49258b58d065b6",
    ),
}
# A positive allowlist at each category. No ratings or unrestricted model output.
GENERAL = """
1boy 1girl animal_ears backlighting beach bird black_background black_eyes
black_hair blonde_hair blue_background blue_eyes blue_hair blue_sky
blurry_background book boots bouquet bow braid brown_eyes brown_hair building
butterfly cat cat_ears city close-up closed_eyes cloud coat colored_pencil_(medium)
depth_of_field dog dress dutch_angle fish floating flower from_above from_behind
from_below from_side full_body glasses gloves gradient_background grass green_eyes
green_hair grey_eyes greyscale hair_ornament hair_ribbon hat indoors jacket
japanese_clothes kimono landscape light_particles lineart long_hair
looking_at_viewer magic monochrome moon multicolored_hair multiple_boys
multiple_girls night night_sky no_humans ocean open_mouth orange_hair outdoors
paintbrush painting_(medium) palette_(object) pen pencil pink_eyes pink_hair
ponytail portrait profile purple_eyes purple_hair rabbit_ears rain red_eyes
red_hair reflection ribbon robot rose running scarf scenery shirt shoes short_hair
simple_background sitting sketch skirt sky smile snow socks solo standing
star_(sky) starry_sky sunset tail traditional_media transparent_background tree
twintails upper_body walking water watercolor_(medium) waves white_background
white_hair window wings yellow_eyes
"""
CHARACTERS = """
cirno eevee flandre_scarlet hakurei_reimu hatsune_miku kagamine_len kagamine_rin
kiki_(majo_no_takkyuubin) kirby kirisame_marisa link mario megurine_luka pikachu
princess_peach remilia_scarlet sakura_miku samus_aran sonic_the_hedgehog
"""
ALLOWED = {"0": frozenset(GENERAL.split()), "4": frozenset(CHARACTERS.split())}


def verify(path, spec):
    size, digest = spec
    if path.is_symlink() or not path.is_file() or path.stat().st_size != size:
        raise ValueError(f"missing or wrong size: {path.name}")
    with path.open("rb") as f:
        if hashlib.file_digest(f, "sha256").hexdigest() != digest:
            raise ValueError(f"SHA-256 mismatch: {path.name}")


def prepare(folder, fetch=False):
    if fetch:
        folder.mkdir(parents=True, exist_ok=True)
    for name, spec in FILES.items():
        dest = folder / name
        if not fetch or dest.exists() or dest.is_symlink():
            verify(dest, spec)
            continue
        request = Request(
            f"{ROOT}/{name}?download=true",
            headers={"User-Agent": "LunaruStyleEngine/3"},
        )
        with TemporaryDirectory(dir=folder) as tmp:
            part = Path(tmp) / name
            with urlopen(request, timeout=90) as src, part.open("xb") as dst:
                while chunk := src.read(1 << 20):
                    if dst.tell() + len(chunk) > spec[0]:
                        raise ValueError("unexpected download length")
                    dst.write(chunk)
            verify(part, spec)
            dest.hardlink_to(part)


def pixels(rgb):
    if rgb.mode != "RGB" or min(rgb.size) < 8 or max(rgb.size) > 8 * min(rgb.size):
        raise ValueError("expected RGB, short side >=8, aspect ratio <=8:1")
    # Resize huge inputs before padding to bound intermediate memory.
    if max(rgb.size) > 4096:
        rgb = rgb.copy()
        rgb.thumbnail((4096, 4096), Image.Resampling.BICUBIC)
    size = max(rgb.size)
    pad = Image.new("RGB", (size, size), "white")
    pad.paste(rgb, ((size - rgb.width) // 2, (size - rgb.height) // 2))
    x = np.asarray(pad.resize((448, 448), Image.Resampling.BICUBIC), dtype=np.float32)
    return x[None, :, :, ::-1].copy()


def select(output, labels, general=0.35, character=0.85, limit=20):
    if (
        not 0 < general <= 1
        or not 0 < character <= 1
        or type(limit) is not int
        or not 1 <= limit <= 50
    ):
        raise ValueError("invalid thresholds or limit")
    if (
        output.shape != (1, len(labels))
        or not np.isfinite(output).all()
        or output.min() < 0
        or output.max() > 1
    ):
        raise ValueError("unexpected tag scores")
    result = {"general": [], "character": []}
    for i in np.argsort(-output[0], kind="stable"):
        cat, name = labels[i]
        if name not in ALLOWED.get(cat, ()):
            continue
        key, cut = ("general", general) if cat == "0" else ("character", character)
        score = float(output[0, i])
        if len(result[key]) < limit and score >= cut:
            result[key].append({"tag": name, "score": score})
    return result


class Tagger:
    def __init__(self, folder, fetch=False):
        prepare(folder, fetch)
        import onnxruntime as ort

        with (folder / "selected_tags.csv").open(encoding="utf-8", newline="") as f:
            self.labels = [(r["category"], r["name"]) for r in csv.DictReader(f)]
        if len(self.labels) != 10861:
            raise ValueError("wrong label count")
        options = ort.SessionOptions()
        options.intra_op_num_threads = 2
        options.inter_op_num_threads = 1
        self.session = ort.InferenceSession(
            str(folder / "model.onnx"),
            sess_options=options,
            providers=["CPUExecutionProvider"],
        )
        (inp,) = self.session.get_inputs()
        (out,) = self.session.get_outputs()
        if inp.shape[1:] != [448, 448, 3] or out.shape[1:] != [len(self.labels)]:
            raise ValueError("unexpected WD graph")
        self.input_name = inp.name

    def tags(self, path, **options):
        image = read_image(path)[0]
        if max(hi - lo for lo, hi in image.getextrema()) < 8:
            return {"general": [], "character": [], "reason": "low_information"}
        (output,) = self.session.run(None, {self.input_name: pixels(image)})
        return select(output, self.labels, **options)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path)
    p.add_argument("images", type=Path, nargs="+")
    p.add_argument(
        "--fetch",
        action="store_true",
        help="download missing pinned public weights and CSV",
    )
    p.add_argument("--general", type=float, default=0.35)
    p.add_argument("--character", type=float, default=0.85)
    p.add_argument("--limit", type=int, default=20)
    args = p.parse_args()
    try:
        model = Tagger(args.folder, args.fetch)
        result = [
            model.tags(
                path, general=args.general, character=args.character, limit=args.limit
            )
            for path in args.images
        ]
        print(
            json.dumps(
                {
                    "model": REPO,
                    "revision": REVISION,
                    "general_cutoff": args.general,
                    "character_cutoff": args.character,
                    "results": result,
                },
                indent=2,
            )
        )
    except (ValueError, RuntimeError, OSError) as e:
        p.exit(1, f"WD inference failed: {e}\n")
