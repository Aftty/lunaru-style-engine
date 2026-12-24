import test from "node:test"
import assert from "node:assert/strict"
import { runModel } from "./runtime.mjs"

for (const scenario of ["missing", "denied", "init", "run", "ok", "both"]) {
  test(scenario, async () => {
    const used = []
    const gpu =
      scenario === "missing"
        ? null
        : {
            requestAdapter: async () => {
              if (scenario === "denied") throw Error("denied")
              return {}
            },
          }
    const ort = {
      InferenceSession: {
        create: async (_, { executionProviders: [ep] }) => {
          used.push(ep)
          if (scenario === "both" || (scenario === "init" && ep === "webgpu")) throw Error("init")
          return {
            release: async () => {},
            run: async () => {
              if (scenario === "run" && ep === "webgpu") throw Error("run")
              return { scores: { data: [0.4, 0.2] }, embedding: { data: Array(64).fill(0.125) } }
            },
          }
        },
      },
    }
    const result = runModel(ort, new Uint8Array(), null, { gpu })
    if (scenario === "both") await assert.rejects(result, /init/)
    else assert.equal((await result).provider, scenario === "ok" ? "webgpu" : "wasm")
    assert.deepEqual(
      used,
      scenario === "ok"
        ? ["webgpu"]
        : ["missing", "denied"].includes(scenario)
          ? ["wasm"]
          : ["webgpu", "wasm"],
    )
  })
}

test("gallery session receives features and returns both similarity vectors", async () => {
  const fakeInput = {}
  const ort = {
    InferenceSession: {
      create: async () => ({
        inputNames: ["features"],
        release: async () => {},
        run: async (feeds) => {
          assert.equal(feeds.features, fakeInput)
          return {
            scores: { data: [0.2, 0.5] },
            embedding: { data: new Float32Array(300) },
            works: { data: [0.1, 0.3, 0.5] },
            artists: { data: [0.1, 0.2] },
          }
        },
      }),
    },
  }
  const result = await runModel(ort, new Uint8Array(), fakeInput, { gpu: null })
  assert.deepEqual(result.works, [0.1, 0.3, 0.5])
  assert.equal(result.embedding.length, 300)
})
