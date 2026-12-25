// Separable bicubic resize, computing only the central 448 pixels on each axis.
function prepareKaloscope({ width, height, data }, full = false) {
  const side = 448,
    short = Math.min(width, height)
  if (short < 8) return null
  const panorama = !full && Math.max(width, height) > 8 * short
  // Match Pillow's round-to-even centering for both views.
  const even = (x) => (x % 1 === 0.5 ? 2 * Math.round(x / 2) : Math.round(x))
  const resized = (extent) =>
    full ? Math.max(1, even((extent / Math.max(width, height)) * side)) : Math.floor((extent * 497) / short)
  function axis(length) {
    const extent = panorama ? short : length
    const offset = Math.floor((length - extent) / 2)
    const n = resized(extent)
    const step = extent / n,
      filter = Math.max(1, step)
    const edge = (n - side) / 2,
      start = full ? -even(-edge) : even(edge)
    return Array.from({ length: side }, (_, i) => {
      if (i + start < 0 || i + start >= n) return null
      const center = (start + i + 0.5) * step
      const left = Math.max(0, Math.floor(center - 2 * filter + 0.5))
      const right = Math.min(extent, Math.floor(center + 2 * filter + 0.5))
      const weights = []
      let sum = 0
      for (let j = left; j < right; j++) {
        const t = Math.abs((j + 0.5 - center) / filter)
        const w = t < 1 ? (1.5 * t - 2.5) * t * t + 1 : t < 2 ? -0.5 * (t - 1) * (t - 2) * (t - 2) : 0
        sum += w
        weights.push(w)
      }
      return {
        first: left + offset,
        kernel: weights.map((w) => Math.sign(w) * Math.round((Math.abs(w) * 4194304) / sum)),
      }
    })
  }
  // Pillow 13 filters the long vertical axis first for tall portraits.
  // Change strides rather than allocating a second full-resolution bitmap.
  const dy = height - resized(height)
  const vertical = !panorama && dy > 0 && dy > 2 * (width - resized(width))
  const stride = vertical ? width * 4 : 4
  const cols = axis(vertical ? height : width),
    rows = axis(vertical ? width : height),
    C = 3 * side
  const clip = (a) => Math.max(0, Math.min(255, Math.floor((a + 2097152) / 4194304)))
  const plane = side * side,
    out = new Float32Array(3 * plane)
  const lo = [255, 255, 255],
    hi = [0, 0, 0],
    mu = [0.485, 0.456, 0.406],
    sigma = [0.229, 0.224, 0.225]
  const cache = new Map()
  function line(y) {
    if (cache.has(y)) return cache.get(y)
    const a = new Uint8Array(C)
    for (let x = 0; x < side; x++) {
      if (!cols[x]) {
        a.fill(255, 3 * x, 3 * x + 3)
        continue
      }
      const { first, kernel } = cols[x]
      const base = (vertical ? first * width + y : y * width + first) * 4
      for (let c = 0; c < 3; c++) {
        let s = 0
        for (let k = 0; k < kernel.length; k++) s += data[base + stride * k + c] * kernel[k]
        a[x * 3 + c] = clip(s)
      }
    }
    cache.set(y, a)
    return a
  }
  for (let y = 0; y < side; y++) {
    const { first, kernel } = rows[y] || { first: 0, kernel: [] }
    for (const old of cache.keys()) if (old < first) cache.delete(old)
    const lines = kernel.map((_, i) => line(first + i))
    for (let i = 0; i < C; i++) {
      let s = 0
      for (let j = 0; j < kernel.length; j++) s += lines[j][i] * kernel[j]
      const v = rows[y] ? clip(s) : 255,
        c = i % 3
      lo[c] = Math.min(lo[c], v)
      hi[c] = Math.max(hi[c], v)
      const x = Math.floor(i / 3)
      out[c * plane + (vertical ? x * side + y : y * side + x)] = Math.fround(
        Math.fround(Math.fround(v / 255) - mu[c]) / sigma[c],
      )
    }
  }
  return hi.every((v, c) => v - lo[c] < 8) ? null : out
}
