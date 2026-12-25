// Probe in this worker: the main thread can expose different WebGPU capabilities.
let adapter, session, Tensor, mobileScores
async function probe(mobile) {
  if (!navigator.gpu || typeof DecompressionStream !== "function") return false
  try {
    adapter = await navigator.gpu.requestAdapter()
    // The FP32 head alone can require a contiguous 321,626,112-byte storage binding.
    const limits = adapter?.limits
    return (
      !!limits &&
      !adapter.info?.isFallbackAdapter &&
      Math.min(limits.maxStorageBufferBindingSize, limits.maxBufferSize) >= (mobile ? 134217728 : 321626112)
    )
  } catch {
    return false
  }
}
async function setup(data) {
  let bytes
  if (data.header) {
    const mobile = await openMobileHead(data.file, data.header)
    bytes = mobile.encoder
    mobileScores = mobile.scores
  } else {
    const buffer = await data.file.arrayBuffer()
    const digest = await crypto.subtle.digest("SHA-256", buffer)
    const hex = Array.from(new Uint8Array(digest), (b) => b.toString(16).padStart(2, "0")).join("")
    if (hex !== data.hash) {
      self.postMessage({ error: "모델 해시가 일치하지 않습니다.", invalid: true })
      return
    }
    bytes = new Uint8Array(buffer)
  }
  const ort = await import(data.moduleUrl)
  ort.env.wasm.numThreads = 1
  let blob = new Blob([data.binary], { type: "application/wasm" })
  if (data.gpu) ort.env.webgpu.adapter = adapter
  if (data.compressed) {
    const stream = blob.stream().pipeThrough(new DecompressionStream("gzip"))
    blob = await new Response(stream, { headers: { "Content-Type": "application/wasm" } }).blob()
  }
  const url = URL.createObjectURL(blob)
  ort.env.wasm.wasmPaths = { wasm: url }
  try {
    session = await ort.InferenceSession.create(bytes, {
      executionProviders: data.gpu ? ["webgpu", "wasm"] : ["wasm"],
      graphOptimizationLevel: "basic",
      enableCpuMemArena: false,
      enableMemPattern: false,
    })
  } finally {
    URL.revokeObjectURL(url)
  }
  if (session.inputNames.length !== 1 || session.outputNames.length !== 1)
    throw Error("모델 구조를 확인하세요.")
  Tensor = ort.Tensor
  self.postMessage({
    ready: true,
    offscreen: typeof OffscreenCanvas === "function" && typeof createImageBitmap === "function",
  })
}

async function predict(pixels) {
  const tensor = new Tensor("float32", pixels, [1, 3, 448, 448])
  const outputs = await session.run({ [session.inputNames[0]]: tensor })
  const result = outputs[session.outputNames[0]]
  try {
    if (
      result.dims.length !== 2 ||
      result.dims[0] !== 1 ||
      result.dims[1] !== (mobileScores ? 2048 : 39261) ||
      !result.data.every(Number.isFinite)
    )
      throw Error("모델 출력이 올바르지 않습니다.")
    if (mobileScores) return await mobileScores(result.data)
    return result.data.slice()
  } finally {
    result.dispose()
    tensor.dispose()
  }
}
function softmax(logits) {
  const peak = logits.reduce((a, b) => Math.max(a, b), -Infinity)
  const values = Float64Array.from(logits, (x) => Math.exp(x - peak))
  const sum = values.reduce((a, b) => a + b, 0)
  return values.map((v) => v / sum)
}

async function handle(data) {
  if (data.probe) return self.postMessage({ gpu: await probe(data.mobile) })
  if (data.file) return setup(data)
  if (data.image) {
    // Decode one image at a time, only after the worker is ready for a new job.
    const bitmap = await createImageBitmap(data.image, {
      colorSpaceConversion: "none",
      imageOrientation: "from-image",
    })
    const { width, height } = bitmap
    if (width * height > 20000000) {
      bitmap.close()
      throw Error("이미지가 너무 큽니다.")
    }
    const canvas = new OffscreenCanvas(width, height)
    const ctx = canvas.getContext("2d", { alpha: false, willReadFrequently: true })
    ctx.fillStyle = "white"
    ctx.fillRect(0, 0, width, height)
    ctx.drawImage(bitmap, 0, 0)
    bitmap.close()
    const pixels = ctx.getImageData(0, 0, width, height)
    canvas.width = canvas.height = 0
    data.pixels = prepareKaloscope(pixels)
    if (data.dual) data.fullPixels = prepareKaloscope(pixels, true)
    data.image = null
  }
  if (!data.pixels || (data.dual && !data.fullPixels))
    return self.postMessage({ empty: true, serial: data.serial })
  const center = await predict(data.pixels)
  if (!data.fullPixels) return self.postMessage({ scores: center, serial: data.serial }, [center.buffer])
  const full = await predict(data.fullPixels)
  const first = softmax(center),
    second = softmax(full)
  const scores = first.map((p, i) => Math.log(Math.max(Number.MIN_VALUE, (p + second[i]) / 2)))
  self.postMessage({ scores, center, full, serial: data.serial }, [scores.buffer, center.buffer, full.buffer])
}
// Rapid file changes must not run two sessions' worth of tensors concurrently.
let queue = Promise.resolve(),
  latest
self.onmessage = ({ data }) => {
  if (data.image || data.pixels) latest = data.serial
  queue = queue
    .then(() => (data.serial && latest !== data.serial ? undefined : handle(data)))
    .catch((error) => {
      self.postMessage({ invalid: !!error.invalid, error: String(error.message || error).slice(0, 180) })
    })
}
