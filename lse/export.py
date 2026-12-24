"""Export, calibrate INT8 on train only and verify with CPU ONNX Runtime."""

import json
from hashlib import sha256

import numpy as np
import onnx
import onnxruntime as ort
import torch
from onnxruntime.quantization import CalibrationDataReader, QuantType, quantize_static
from torch.utils.data import DataLoader

from .images import SIZES
from .model import load
from .train import checked_test, metrics, predict


class Reader(CalibrationDataReader):
    def __init__(self, dataset):
        self.batches = iter(DataLoader(dataset, batch_size=16))

    def get_next(self):
        batch = next(self.batches, None)
        return None if batch is None else {"image": batch[0].numpy()}


def session(path):
    options = ort.SessionOptions()
    options.intra_op_num_threads = 1
    options.inter_op_num_threads = 1
    return ort.InferenceSession(
        str(path), sess_options=options, providers=["CPUExecutionProvider"]
    )


@torch.inference_mode()
def export(corpus, path, out):
    model, meta = load(path)
    test = checked_test(corpus, meta)
    z, s, y = predict(model, test)
    sample = torch.zeros(1, 3, SIZES[meta["arch"]], SIZES[meta["arch"]])
    out.mkdir(parents=True, exist_ok=False)
    report = {
        "checkpoint_bytes": path.stat().st_size,
        "torch": metrics(z, s, y, meta["threshold"]),
    }
    for mode in ("fp32", "fp16", "int8"):
        dest = out / f"{mode}.onnx"
        if mode == "int8":
            quantize_static(
                str(out / "fp32.onnx"),
                str(dest),
                Reader(corpus.dataset("train", meta["arch"])),
                activation_type=QuantType.QUInt8,
                weight_type=QuantType.QInt8,
                per_channel=True,
                op_types_to_quantize=["Conv", "Gemm", "MatMul"],
            )
        else:
            if mode == "fp16":
                model = model.half()
                sample = sample.half()
            torch.onnx.export(
                model,
                sample,
                str(dest),
                opset_version=17,
                dynamo=False,
                input_names=["image"],
                output_names=["embedding", "scores"],
                dynamic_axes={
                    k: {0: "batch"} for k in ("image", "embedding", "scores")
                },
            )
        graph = onnx.load(dest)
        onnx.checker.check_model(graph)
        if mode == "int8" and not any(
            node.op_type == "QuantizeLinear" for node in graph.graph.node
        ):
            raise ValueError("quantization failed")
        runner = session(dest)
        outputs = [
            runner.run(
                None,
                {
                    "image": x.numpy().astype(
                        np.float16 if mode == "fp16" else np.float32
                    )
                },
            )
            for x, _ in DataLoader(test, batch_size=16)
        ]
        a, b = (torch.from_numpy(np.concatenate(t)).float() for t in zip(*outputs))
        if not torch.isfinite(a).all() or not torch.isfinite(b).all():
            raise ValueError("nonfinite exported output")
        if mode == "fp32":
            torch.testing.assert_close(a, z, atol=1e-5, rtol=1e-4)
            torch.testing.assert_close(b, s, atol=1e-5, rtol=1e-4)
        report[mode] = dict(
            bytes=dest.stat().st_size,
            sha256=sha256(dest.read_bytes()).hexdigest(),
            max_embedding_error=float((a - z).abs().max()),
            max_score_error=float((b - s).abs().max()),
            changed_top1=int((b.argmax(1) != s.argmax(1)).sum()),
            **metrics(a, b, y, meta["threshold"]),
        )
    (out / "metadata.json").write_text(
        json.dumps(dict(**meta, size=SIZES[meta["arch"]], report=report), indent=2)
    )
    return report
