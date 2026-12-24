// One query: an NCHW tensor for the CNN or a [1,300] descriptor for the gallery.
export async function runModel(ort, bytes, input, { gpu = globalThis.navigator?.gpu } = {}) {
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
      session = await ort.InferenceSession.create(bytes.slice(), { executionProviders: [provider] })
      const gallery = session.inputNames?.[0] === "features"
      const result = await session.run(gallery ? { features: input } : { image: input })
      const extra = gallery
        ? { works: Array.from(result.works.data), artists: Array.from(result.artists.data) }
        : {}
      const scores = Array.from(result.scores.data)
      const embedding = Array.from(result.embedding.data)
      if (
        !scores.length ||
        embedding.length !== (gallery ? 300 : 64) ||
        Object.values(extra).some((a) => !a.length || !a.every(Number.isFinite)) ||
        !scores.every(Number.isFinite) ||
        !embedding.every(Number.isFinite)
      ) {
        throw new Error("Invalid model output")
      }
      return { provider, adapter, fallback, scores, embedding, ...extra }
    } catch (error) {
      if (provider === "wasm") throw error
      fallback = "webgpu_failed"
    } finally {
      if (session) await session.release().catch(() => {})
    }
  }
}
