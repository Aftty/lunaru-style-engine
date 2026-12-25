// Run by scripts/check_mobile_v5.py. Validate the actual worker functions in Node 22+.
import assert from "node:assert/strict"
import { openAsBlob } from "node:fs"
import { readFile, writeFile } from "node:fs/promises"

const [path, headerHash, root, benchmark] = process.argv.slice(2)
const code = await readFile(new URL("../lse/studio/mobile-head.js", import.meta.url), "utf8")
const { openMobileHead } = await import(
  "data:text/javascript;base64," + Buffer.from(code + "\nexport { openMobileHead }").toString("base64")
)
const file = await openAsBlob(path)
if (benchmark) {
  await measureWasm()
} else {
  await checkHead()
}

// Run once per fresh process. Include model verification, ORT setup and one full inference.
// maxRSS is for the whole Node process, in KiB on Linux.
async function measureWasm() {
  const ort = await import("onnxruntime-web/wasm")
  ort.env.wasm.numThreads = 1
  const input = await readFile(root + "/pixels.bin")
  const tensor = new ort.Tensor(
    "float32",
    new Float32Array(input.buffer, input.byteOffset, 3 * 448 * 448),
    [1, 3, 448, 448],
  )
  const start = performance.now()
  let bytes, scores
  if (benchmark === "mobile") {
    const mobile = await openMobileHead(file, headerHash)
    scores = mobile.scores
    bytes = mobile.encoder
  } else {
    assert.equal(benchmark, "int8")
    bytes = new Uint8Array(await file.arrayBuffer())
    const digest = await crypto.subtle.digest("SHA-256", bytes)
    assert.equal(Buffer.from(digest).toString("hex"), headerHash)
  }
  const session = await ort.InferenceSession.create(bytes, {
    executionProviders: ["wasm"],
    graphOptimizationLevel: "basic",
    enableCpuMemArena: false,
    enableMemPattern: false,
  })
  bytes = null
  const ready = performance.now()
  const outputs = await session.run({ [session.inputNames[0]]: tensor })
  const x = outputs[session.outputNames[0]].data
  const logits = scores ? await scores(x) : x
  const stop = performance.now()
  assert.equal(logits.length, 39261)
  assert.ok(logits.every(Number.isFinite))
  console.log(
    JSON.stringify({
      onnxruntime_web: ort.env.versions.web,
      threads: 1,
      node: process.version,
      process_max_rss_kib: process.resourceUsage().maxRSS,
      top1: logits.indexOf(Math.max(...logits)),
      load_ms: ready - start,
      first_infer_ms: stop - ready,
    }),
  )
}

async function checkHead() {
  const { encoder, scores } = await openMobileHead(file, headerHash)
  const input = await readFile(root + "/input.bin")
  assert.equal(input.byteLength % 8192, 0)
  const result = [],
    times = []
  for (let i = 0; i < input.byteLength; i += 8192) {
    const x = new Float32Array(input.buffer, input.byteOffset + i, 2048)
    const start = performance.now()
    const logits = await scores(x)
    times.push(performance.now() - start)
    assert.equal(logits.length, 39261)
    result.push(Buffer.from(logits.buffer))
  }
  await writeFile(root + "/output.bin", Buffer.concat(result))
  await assert.rejects(scores(new Float32Array(32)))
  await assert.rejects(scores(new Float32Array(2048).fill(NaN)))
  const offsets = [0, 4096, file.size - 1]
  for (const pos of offsets) {
    const b = new Uint8Array(await file.slice(pos, pos + 1).arrayBuffer())
    b[0] ^= 1
    const corrupted = new Blob([file.slice(0, pos), b, file.slice(pos + 1)])
    await assert.rejects(openMobileHead(corrupted, headerHash), { invalid: true })
  }
  assert.ok(encoder.length)
  console.log(
    JSON.stringify({
      node: process.version,
      head_ms: times,
      invalid_inputs_rejected: true,
      changed_byte_rejected_at: offsets,
    }),
  )
}
