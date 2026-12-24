// Runs on one local WASM thread. Only a pinned model is accepted.
let session
self.onmessage = async ({ data }) => {
  try {
    if (data.file) {
      const buffer = await data.file.arrayBuffer()
      const digest = await crypto.subtle.digest("SHA-256", buffer)
      const hex = Array.from(new Uint8Array(digest), (b) => b.toString(16).padStart(2, "0")).join("")
      if (hex !== data.hash) throw Error("모델 해시가 일치하지 않습니다.")
      const ort = await import(data.moduleUrl)
      ort.env.wasm.numThreads = 1
      // A module loaded from a blob cannot resolve a relative WASM filename.
      const url = URL.createObjectURL(new Blob([data.binary], { type: "application/wasm" }))
      ort.env.wasm.wasmPaths = { wasm: url }
      session = await ort.InferenceSession.create(new Uint8Array(buffer), {
        executionProviders: ["wasm"],
        graphOptimizationLevel: "basic",
        enableCpuMemArena: false,
        enableMemPattern: false,
      })
      URL.revokeObjectURL(url)
      if (session.inputNames.length !== 1 || session.outputNames.length !== 1)
        throw Error("모델 구조를 확인하세요.")
      self.Tensor = ort.Tensor
      self.postMessage({ ready: true })
      return
    }
    async function predict(pixels) {
      const tensor = new self.Tensor("float32", pixels, [1, 3, 448, 448])
      const outputs = await session.run({ [session.inputNames[0]]: tensor })
      const result = outputs[session.outputNames[0]]
      if (
        result.dims.length !== 2 ||
        result.dims[0] !== 1 ||
        result.dims[1] !== 39261 ||
        !result.data.every(Number.isFinite)
      )
        throw Error("모델 출력이 올바르지 않습니다.")
      return result.data.slice()
    }
    function softmax(logits) {
      const peak = logits.reduce((a, b) => Math.max(a, b), -Infinity)
      const values = Float64Array.from(logits, (x) => Math.exp(x - peak))
      const sum = values.reduce((a, b) => a + b, 0)
      return values.map((v) => v / sum)
    }
    let scores = await predict(data.pixels)
    if (data.fullPixels) {
      // Run the two frames sequentially to keep the peak allocation low.
      const center = softmax(scores)
      const full = softmax(await predict(data.fullPixels))
      scores = center.map((p, i) => Math.log(Math.max(Number.MIN_VALUE, (p + full[i]) / 2)))
    }
    self.postMessage({ scores, serial: data.serial }, [scores.buffer])
  } catch (err) {
    self.postMessage({ error: String(err.message || err).slice(0, 180) })
  }
}
