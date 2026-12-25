"""Pack the pinned LSE INT8 Kaloscope 2.0 model for streamed classification.

The LSE5 v1 file starts with 4096 bytes. Six little-endian uint32s (magic,
version, encoder bytes, columns, classes, rows per chunk) precede SHA-256
digests, in data order. Hash the full padded header to pin all the chunks.
The encoder is unmodified ONNX up to and including the last batch norm.
Encoder chunks are 2 MiB except the last. Each head chunk is contiguous
INT8 rows, then little-endian float32 per-row scales, then float32 biases.
The last chunk uses the remaining rows only. This is a derivative of
Kaloscope 2.0 (Apache-2.0); distribute with the model notices and license.
"""

import argparse
import hashlib
import json
import struct
from pathlib import Path

import onnx
from onnx import helper, numpy_helper

SOURCE = "9fbc1f83e503000e0da4430a2ef67729721bd705984c5dac7f529b94dce0eb91"
HEADER, ROWS, WIDTH, CLASSES = 4096, 1024, 2048, 39261


def split(raw):
    if hashlib.sha256(raw).hexdigest() != SOURCE:
        raise ValueError("expected LSE Kaloscope 2.0 int8.onnx")
    model = onnx.load_model_from_string(raw)
    g = model.graph
    gemm = g.node[-1]
    dense = next(n for n in g.node if gemm.input[1] in n.output)
    if gemm.op_type != "Gemm" or dense.op_type != "DequantizeLinear":
        raise ValueError("unexpected output head")
    matrix, scale = dense.input
    bias = gemm.input[2]
    weights = {t.name: t for t in g.initializer if t.name in {matrix, scale, bias}}
    values = tuple(numpy_helper.to_array(weights[k]) for k in (matrix, scale, bias))
    for t in weights.values():
        g.initializer.remove(t)
    del g.output[:]
    g.output.append(
        helper.make_tensor_value_info(
            gemm.input[0], onnx.TensorProto.FLOAT, ["batch_size", WIDTH]
        )
    )
    g.node.remove(dense)
    del g.node[-1]
    onnx.checker.check_model(model)
    return model.SerializeToString(), *values


def chunks(encoder, matrix, scale, bias):
    for i in range(0, len(encoder), ROWS * WIDTH):
        yield encoder[i : i + ROWS * WIDTH]
    for i in range(0, CLASSES, ROWS):
        rows = slice(i, i + ROWS)
        yield (
            matrix[rows].tobytes()
            + scale[rows].astype("<f4").tobytes()
            + bias[rows].astype("<f4").tobytes()
        )


def pack(source: Path, output: Path):
    parts = split(source.read_bytes())
    encoder_size = len(parts[0])
    header = struct.pack("<4s5I", b"LSE5", 1, encoder_size, WIDTH, CLASSES, ROWS)
    hashes = b"".join(hashlib.sha256(c).digest() for c in chunks(*parts))
    header = (header + hashes).ljust(HEADER, b"\0")
    size = HEADER + encoder_size + CLASSES * (WIDTH + 8)
    if len(header) != HEADER:
        raise ValueError("invalid header size")
    digest = hashlib.sha256(header)
    with output.open("xb") as stream:
        stream.write(header)
        for block in chunks(*parts):
            digest.update(block)
            stream.write(block)
    if output.stat().st_size != size:
        raise ValueError("invalid model size")
    return {
        "size": size,
        "sha256": digest.hexdigest(),
        "header_sha256": hashlib.sha256(header).hexdigest(),
        "encoder_bytes": encoder_size,
        "chunk_rows": ROWS,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    print(json.dumps(pack(**vars(parser.parse_args())), indent=2))
