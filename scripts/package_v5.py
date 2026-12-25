"""Bundle the reviewed Studio and mobile model for extraction in one directory."""

import argparse
from hashlib import file_digest
from pathlib import Path
from shutil import copyfileobj
from zipfile import ZIP_STORED, ZipFile, ZipInfo

MODEL = "0b0cf7a59c78fe9d48cc30f82badce147a5d3a35f8905b976dcc660d9cf6b71c"
STUDIO = "Lunaru-Vision-5"
MEMBERS = {
    STUDIO + ".html",
    "LICENSE",
    "NOTICE.md",
    "Apache-2.0.txt",
    "runtime-and-mapping.txt",
    "heathcliff01-Kaloscope2.0.md",
    "DraconicDragon-Kaloscope-onnx.md",
    "HTML-SHA256.txt",
}


def package(folder):
    mobile = folder / "mobile.lse5"
    with mobile.open("rb") as stream:
        if file_digest(stream, "sha256").hexdigest() != MODEL:
            raise ValueError("wrong mobile model")
    target = folder / (STUDIO + "-Mobile.zip")
    with ZipFile(folder / (STUDIO + ".zip")) as studio:
        if sorted(studio.namelist()) != sorted(MEMBERS):
            raise ValueError("incomplete or unexpected studio files")
        # Fixed fields and no recompression keep the hash portable between runners.
        with ZipFile(target, "x", compression=ZIP_STORED) as out:
            for name in sorted(MEMBERS | {mobile.name}):
                info = ZipInfo(name, (2026, 1, 1, 0, 0, 0))
                info.create_system = 3
                info.external_attr = 0o100644 << 16
                source = mobile.open("rb") if name == mobile.name else studio.open(name)
                with source, out.open(info, "w") as stream:
                    copyfileobj(source, stream, length=1024 * 1024)
    return target


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("folder", type=Path)
    print(package(cli.parse_args().folder))
