// Local test only. Serve a strict allowlist and one deterministic numeric tensor.
import { createServer } from "node:http"
import { readFile } from "node:fs/promises"
import { chromium } from "playwright-core"
import assert from "node:assert/strict"

const root = new URL(".", import.meta.url)
const model = await readFile(process.argv[2])
const expected = JSON.parse(await readFile(process.argv[3], "utf8"))
const server = createServer(async ({ url }, response) => {
  if (url === "/") return response.end("<!doctype html><title>LSE runtime test</title>")
  if (url === "/model") return response.end(model)
  if (url === "/runtime.mjs" || /^\/ort[\w.-]+\.(wasm|mjs)$/.test(url)) {
    try {
      const path = url === "/runtime.mjs" ? "runtime.mjs" : "node_modules/onnxruntime-web/dist" + url
      const file = await readFile(new URL(path, root))
      response.setHeader("Content-Type", url.endsWith(".wasm") ? "application/wasm" : "text/javascript")
      return response.end(file)
    } catch {}
  }
  response.writeHead(404).end()
})
await new Promise((resolve) => server.listen(0, "127.0.0.1", resolve))
let browser
try {
  browser = await chromium.launch({ executablePath: process.env.CHROMIUM || "/usr/bin/chromium" })
  const page = await browser.newPage()
  await page.goto("http://127.0.0.1:" + server.address().port)
  for (const forceWasm of [true, false]) {
    const result = await page.evaluate(
      async ({ forceWasm, size, features }) => {
        const { runModel } = await import("/runtime.mjs")
        const ort = await import("/ort.webgpu.min.mjs")
        ort.env.wasm.numThreads = 1
        const bytes = new Uint8Array(await (await fetch("/model")).arrayBuffer())
        const signal = Float32Array.from({ length: 3 * size * size }, (_, i) => ((i % 257) - 128) / 64)
        const tensor = features
          ? new ort.Tensor("float32", Float32Array.from(features), [1, features.length])
          : new ort.Tensor("float32", signal, [1, 3, size, size])
        return runModel(ort, bytes, tensor, forceWasm ? { gpu: null } : {})
      },
      { forceWasm, size: expected.size, features: expected.features },
    )
    if (forceWasm) assert.equal(result.provider, "wasm")
    const { scores, embedding, artists, works, ...info } = result
    function error(values, ref) {
      assert.equal(values.length, ref.length)
      return values.reduce((m, x, i) => Math.max(m, Math.abs(x - ref[i])), 0)
    }
    const maxError = Math.max(
      error(scores, expected.scores),
      error(embedding, expected.embedding),
      expected.features ? Math.max(error(artists, expected.artists), error(works, expected.works)) : 0,
    )
    assert.ok(maxError < 1e-4)
    console.log(JSON.stringify({ browser: browser.version(), forceWasm, ...info, maxError }))
  }
} finally {
  await browser?.close()
  server.close()
}
