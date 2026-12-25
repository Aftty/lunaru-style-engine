// LSE5 v1. The trusted header digest pins both the encoder and every classifier block.
// A worker retains a Blob (immutable snapshot), never a dequantized 39261×2048 matrix.
async function openMobileHead(file, headerHash) {
  const HEADER = 4096, WIDTH = 2048, CLASSES = 39261, ROWS = 1024
  function invalid() {
    throw Object.assign(new Error("모바일 모델의 형식이나 해시가 일치하지 않습니다."), { invalid: true })
  }
  async function hash(bytes) {
    return new Uint8Array(await crypto.subtle.digest("SHA-256", bytes))
  }
  const header = await file.slice(0, HEADER).arrayBuffer()
  const digest = await hash(header)
  if (header.byteLength !== HEADER ||
      Array.from(digest, (b) => b.toString(16).padStart(2, "0")).join("") !== headerHash) invalid()
  const [magic, version, length, width, classes, rows] = new Uint32Array(header, 0, 6)
  if (magic !== 0x3545534c || version !== 1 || width !== WIDTH || classes !== CLASSES ||
      rows !== ROWS || file.size !== HEADER + length + CLASSES * (WIDTH + 8)) invalid()

  let offset = HEADER, index = 24
  async function read(n) {
    const bytes = await file.slice(offset, offset + n).arrayBuffer()
    const expected = new Uint8Array(header, index, 32)
    if (bytes.byteLength !== n || !(await hash(bytes)).every((value, i) => value === expected[i])) invalid()
    offset += n
    index += 32
    return bytes
  }

  const encoder = new Uint8Array(length)
  for (let i = 0; i < length; i += WIDTH * ROWS) {
    encoder.set(new Uint8Array(await read(Math.min(length - i, WIDTH * ROWS))), i)
  }
  // Also verify the entire head before enabling automatic storage in IndexedDB.
  for (let i = 0; i < CLASSES; i += ROWS) {
    await read(Math.min(CLASSES - i, ROWS) * (WIDTH + 8))
  }
  return { encoder, scores: streamedClassifier(file, HEADER + length, CLASSES, WIDTH, ROWS) }
}

// Keep this closure independent of the encoder buffer, which can be collected after ORT setup.
function streamedClassifier(file, start, classes, width, rows) {
  return async function scores(x) {
    if (x.length !== width || !x.every(Number.isFinite)) throw Error("특징 벡터가 올바르지 않습니다.")
    const logits = new Float32Array(classes)
    for (let i = 0; i < classes; i += rows) {
      const count = Math.min(classes - i, rows)
      const offset = start + i * (width + 8)
      const chunk = await file.slice(offset, offset + count * (width + 8)).arrayBuffer()
      const weights = new Int8Array(chunk, 0, count * width)
      const scale = new Float32Array(chunk, count * width, count)
      const bias = new Float32Array(chunk, count * (width + 4), count)
      for (let r = 0; r < count; r++) {
        let dot = 0
        // The pinned Gemm uses transB=1, alpha=beta=1. Apply one scale per row.
        for (let j = 0, k = r * width; j < width; j += 4, k += 4) {
          dot += weights[k] * x[j] + weights[k + 1] * x[j + 1] +
            weights[k + 2] * x[j + 2] + weights[k + 3] * x[j + 3]
        }
        logits[i + r] = dot * scale[r] + bias[r]
      }
    }
    if (!logits.every(Number.isFinite)) throw Error("작가 분류 결과가 올바르지 않습니다.")
    return logits
  }
}
