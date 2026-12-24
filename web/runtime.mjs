// Accept standardized NCHW floats. Preprocessing stays in Python in v0.1.
export async function runModel(ort, bytes, input, {gpu = globalThis.navigator?.gpu} = {}) {
  let adapter = false
  try {
    adapter = Boolean(await gpu?.requestAdapter())
  } catch {
    // Some browsers expose the API but disallow adapter creation.
  }
  let fallback = adapter ? null : "no_adapter"
  for (const provider of adapter ? ["webgpu", "wasm"] : ["wasm"]) {
    let session
    try {
      session = await ort.InferenceSession.create(bytes.slice(), {executionProviders: [provider]})
      const result = await session.run({image: input})
      const scores = Array.from(result.scores.data)
      const embedding = Array.from(result.embedding.data)
      if (!scores.length || embedding.length !== 64 ||
          !scores.every(Number.isFinite) || !embedding.every(Number.isFinite)) {
        throw new Error("Invalid model output")
      }
      return {provider, adapter, fallback, scores, embedding}
    } catch (error) {
      if (provider === "wasm") throw error
      fallback = "webgpu_failed"
    } finally {
      if (session) await session.release().catch(() => {})
    }
  }
}
