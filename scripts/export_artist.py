"""Export a small Danbooru projection ONNX, with tags embedded in model metadata."""

import argparse
import json
from hashlib import sha256
from pathlib import Path

import numpy as np
import onnx
import onnxruntime as ort
from onnx import TensorProto as T
from onnx import helper as h
from onnx.numpy_helper import from_array

from lse import __version__, artist
from lse.kaloscope import load_labels
from lse.safebooru import registry


def graph(head, digest):
    """The output axis includes a separate null slot for every unresolved class."""
    count = len(head.names)
    n = len(head.groups)
    canonical = [head.names[group[0]] for group in head.groups]
    index = head.index
    tag_ids = np.array([index["tags"].get(t, 0) for t in canonical], dtype=np.int64)
    initializers = [
        from_array(head.dest, "targets"),
        from_array(np.zeros(n, np.float32), "empty"),
        from_array(tag_ids, "tag_ids"),
    ]
    nodes = [
        h.make_node("Softmax", ["logits"], ["votes"], axis=1),
        h.make_node("ReduceMean", ["votes"], ["average"], axes=[0], keepdims=0),
        h.make_node(
            "ScatterElements",
            ["empty", "targets", "average"],
            ["scores"],
            axis=0,
            reduction="add",
        ),
    ]
    inputs = [h.make_tensor_value_info("logits", T.FLOAT, [2, count])]
    outputs = [
        h.make_tensor_value_info("scores", T.FLOAT, [n]),
        h.make_tensor_value_info("tag_ids", T.INT64, [n]),
    ]
    if guard := index.get("print_guard"):
        inputs.append(h.make_tensor_value_info("unit_descriptor", T.FLOAT, [300]))
        initializers.extend(
            [
                from_array(np.array(guard["vectors"], np.float32), "prints"),
                from_array(np.array(guard["threshold"], np.float32), "boundary"),
            ]
        )
        nodes.extend(
            [
                h.make_node("MatMul", ["prints", "unit_descriptor"], ["similarities"]),
                h.make_node(
                    "ReduceMax", ["similarities"], ["nearest"], axes=[0], keepdims=0
                ),
                h.make_node(
                    "GreaterOrEqual", ["nearest", "boundary"], ["print_reference"]
                ),
            ]
        )
        outputs.append(h.make_tensor_value_info("print_reference", T.BOOL, []))
    model = h.make_model(
        h.make_graph(
            nodes, "Danbooru artist projection", inputs, outputs, initializers
        ),
        ir_version=9,
        opset_imports=[h.make_opsetid("", 17)],
        producer_name="Lunaru Style Engine",
        producer_version=__version__,
    )
    h.set_model_props(
        model,
        {
            "artist_tags": json.dumps(
                canonical, ensure_ascii=False, separators=(",", ":")
            ),
            "source": index["source"],
            "checked_utc": index["checked_utc"],
            "adapter_sha256": digest,
            "mapping_sha256": index["mapping_sha256"],
            "model_sha256": index["model_sha256"],
            "usage": "Kaloscope 2.0 by heathcliff01, ONNX by DraconicDragon. "
            "Class mapping grouped by Danbooru artist tags. Local research and education. "
            "Withhold on print_reference, tied or low top score, or winning tag ID 0.",
        },
    )
    onnx.checker.check_model(model)
    return model.SerializeToString()


def export(tags, mapping, output):
    index = registry(tags, artist.HOST)
    head = artist.ArtistHead(index, load_labels(mapping))
    raw = graph(head, sha256(tags.read_bytes()).hexdigest())
    sess = ort.InferenceSession(raw, providers=["CPUExecutionProvider"])
    names = json.loads(sess.get_modelmeta().custom_metadata_map["artist_tags"])
    rng = np.random.default_rng(101)
    errors = []
    for k in range(4):
        logits = rng.normal(size=(2, len(head.names))).astype(np.float32)
        if k >= 2:
            # Exercise a merged artist even if it is rare in the predictions.
            group = next((g for g in head.groups if len(g) > 1), head.groups[0])
            logits[:, group] = 12
        data = {"logits": logits}
        if guard := index.get("print_guard"):
            x = (
                np.asarray(guard["vectors"][0], np.float32)
                if k % 2
                else rng.random(300, dtype=np.float32)
            )
            data["unit_descriptor"] = x / np.linalg.norm(x)
        scores, tag_ids, *held = sess.run(None, data)
        expected = head.pool(artist.project(logits, len(head.names)))
        errors.append(float(np.max(np.abs(scores - expected))))
        if (
            errors[-1] > 1e-5
            or scores.argmax() != expected.argmax()
            or [index["tags"].get(name, 0) for name in names] != tag_ids.tolist()
            or (guard and bool(held[0]) != artist.resembles_print(guard, x))
        ):
            raise ValueError("ONNX projection check failed")
    with output.open("xb") as stream:
        stream.write(raw)
    return {
        "bytes": len(raw),
        "sha256": sha256(raw).hexdigest(),
        "slots": len(names),
        "verified_tags": len(names) - names.count(None),
        "synthetic_checks": len(errors),
        "max_score_error": max(errors),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("tags", "mapping", "output"):
        parser.add_argument(name, type=Path)
    print(json.dumps(export(**vars(parser.parse_args())), indent=2))
