"""Linux CPU batch-one microbenchmark, one fresh process per format."""

import json
import resource
import sys
import time
from pathlib import Path

import numpy as np


def measure(path):
    if path.suffix == ".pt":
        import torch

        from lse.images import SIZES
        from lse.model import load

        torch.set_num_threads(1)
        torch.set_grad_enabled(False)
        model, meta = load(path)
        size = SIZES[meta["arch"]]
        x = torch.from_numpy(signal(size))

        def run():
            return model(x)
    else:
        import onnxruntime as ort

        opts = ort.SessionOptions()
        opts.intra_op_num_threads = opts.inter_op_num_threads = 1
        runner = ort.InferenceSession(
            str(path), sess_options=opts, providers=["CPUExecutionProvider"]
        )
        spec = runner.get_inputs()[0]
        x = signal(spec.shape[-1]).astype(
            np.float16 if spec.type == "tensor(float16)" else np.float32
        )

        def run():
            return runner.run(None, {"image": x})

    for _ in range(30):
        run()
    samples = []
    for _ in range(300):
        start = time.perf_counter_ns()
        run()
        samples.append((time.perf_counter_ns() - start) / 1e6)
    return {
        "model": path.name,
        "bytes": path.stat().st_size,
        "p50_ms": float(np.median(samples)),
        "p95_ms": float(np.percentile(samples, 95)),
        "peak_rss_mib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024,
    }


def signal(size):
    return np.random.default_rng(123).standard_normal(
        (1, 3, size, size), dtype=np.float32
    )


if __name__ == "__main__":
    print(json.dumps(measure(Path(sys.argv[1]))))
