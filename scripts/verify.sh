#!/usr/bin/env bash
# From the repository root in the installed Python environment.
set -euo pipefail
out="${1:-runs/verify}"
mkdir -p "$(dirname "$out")"
mkdir "$out"
python scripts/fixture.py "$out/data"
manifest="$out/data/manifest.json"
model="$out/synthetic.pt"
lse audit "$manifest" >"$out/audit.json"
lse train "$manifest" "$model" >"$out/train.json"
lse evaluate "$manifest" "$model" >"$out/evaluation.json"
lse infer "$model" "$out/data/dots-000.png" --compare "$out/data/rings-000.png" --embedding >"$out/inference.json"
lse export "$manifest" "$model" "$out/onnx" >"$out/export.json"
python scripts/web_reference.py "$model" >"$out/reference.json"
for file in "$model" "$out"/onnx/*.onnx
do
    python scripts/benchmark.py "$file" >>"$out/benchmarks.jsonl"
done
cat "$out/evaluation.json" "$out/benchmarks.jsonl"
