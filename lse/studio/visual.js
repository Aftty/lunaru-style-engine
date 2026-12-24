// JS counterpart of lse.visual and lse.gallery. No remote inference or third-party code.
function extract(image) {
  const { width: W, height: H, data } = image
  const scale = Math.min(1, 192 / Math.max(W, H))
  const w = Math.max(1, Math.round(W * scale)),
    h = Math.max(1, Math.round(H * scale)),
    n = w * h
  const bins = new Map(),
    luma = new Uint8Array(n),
    hist = new Float64Array(300)
  let sum = 0,
    sumSq = 0,
    value = 0,
    sat = 0,
    warmth = 0,
    contrastX = 0,
    contrastY = 0
  let edges = 0,
    ridges = 0,
    flat = 0
  const mins = [255, 255, 255],
    maxs = [0, 0, 0]
  const xThird = Math.max(1, Math.floor(w / 3)),
    yThird = Math.max(1, Math.floor(h / 3))
  const clip = (v) => Math.min(7, Math.max(0, v))
  for (let j = 0; j < h; j++)
    for (let i = 0; i < w; i++) {
      let r = 0,
        g = 0,
        b = 0
      for (let sy = 0; sy < 4; sy++)
        for (let sx = 0; sx < 4; sx++) {
          const y = Math.floor((((j * 4 + sy) * 2 + 1) * H) / (h * 8))
          const x = Math.floor((((i * 4 + sx) * 2 + 1) * W) / (w * 8))
          const k = 4 * (y * W + x)
          r += data[k]
          g += data[k + 1]
          b += data[k + 2]
        }
      r = (r + 8) >> 4
      g = (g + 8) >> 4
      b = (b + 8) >> 4
      const code = ((r >> 3) << 10) + ((g >> 3) << 5) + (b >> 3)
      const block = bins.get(code) || {
        code,
        bucket: [r >> 3, g >> 3, b >> 3],
        rgb: [0, 0, 0],
        count: 0,
      }
      block.count++
      for (const [c, v] of [r, g, b].entries()) {
        mins[c] = Math.min(mins[c], v)
        maxs[c] = Math.max(maxs[c], v)
        block.rgb[c] += v
      }
      bins.set(code, block)
      const Y = (54 * r + 183 * g + 19 * b + 128) >> 8
      luma[j * w + i] = Y
      const hi = Math.max(r, g, b),
        saturation = (hi - Math.min(r, g, b)) / Math.max(1, hi)
      sum += Y
      sumSq += Y * Y
      sat += saturation
      value += hi
      warmth += r - b
      contrastX += Y * ((i < xThird) - (i >= w - xThird))
      contrastY += Y * ((j < yThird) - (j >= h - yThird))
      hist[(r >> 6) * 16 + (g >> 6) * 4 + (b >> 6)]++
      hist[64 + 8 * clip(Math.floor((r - g + 96) / 24)) + clip(Math.floor((r + g - 2 * b + 192) / 48))]++
      hist[128 + Math.min(11, Math.floor(saturation * 12))]++
      hist[140 + (Y >> 4)]++
    }
  for (const [level, d] of [1, 2, 4].entries()) {
    for (let j = 0; j < h; j++)
      for (let i = 0; i < w; i++) {
        const left = luma[j * w + Math.max(i - d, 0)],
          right = luma[j * w + Math.min(i + d, w - 1)]
        const up = luma[Math.max(j - d, 0) * w + i],
          down = luma[Math.min(j + d, h - 1) * w + i],
          y = luma[j * w + i]
        const span = Math.max(y, left, right, up, down) - Math.min(y, left, right, up, down)
        const strength = (span >= 5) + (span >= 12) + (span >= 24) + (span >= 48) + (span >= 96)
        const angle = (Math.floor((Math.atan2(down - up, right - left) * 8) / Math.PI + 0.5) + 8) % 8
        hist[156 + level * 48 + strength * 8 + angle]++
        if (d === 1) {
          edges += span >= 24
          flat += span < 5
        }
        if (d === 2) ridges += Math.max(Math.min(left, right), Math.min(up, down)) - y >= 24
      }
  }
  const light = sum / (n * 255),
    contrast = Math.sqrt(Math.max(0, sumSq / n - (sum / n) ** 2)) / 255
  const dx = contrastX / (255 * xThird * h),
    dy = contrastY / (255 * yThird * w)
  const balance =
    Math.max(Math.abs(dx), Math.abs(dy)) < 0.08
      ? "even"
      : Math.abs(dx) > Math.abs(dy)
        ? dx > 0
          ? "left"
          : "right"
        : dy > 0
          ? "top"
          : "bottom"
  const tone = light >= 0.65 ? "light" : light < 0.36 ? "dark" : "mid"
  const chroma = sat / n < 0.22 ? "muted" : sat / n >= 0.52 ? "vivid" : "moderate"
  warmth /= n * 255
  const temperature = warmth > 0.055 ? "warm" : warmth < -0.055 ? "cool" : "neutral"
  const histogram = Array.from(hist.slice(140, 156), (v) => v / n)
  return {
    raw: Array.from(hist, (v) => Math.sqrt(v / n)),
    visual: {
      width: W,
      height: H,
      palette: cutPalette([...bins.values()], n),
      luma: light,
      value: value / (255 * n),
      saturation: sat / n,
      contrast,
      warmth,
      histogram,
      shadows: histogram.slice(0, 4).reduce((a, b) => a + b),
      highlights: histogram.slice(-4).reduce((a, b) => a + b),
      light_balance: balance,
      edge_density: edges / n,
      dark_ridges: ridges / n,
      flat_area: flat / n,
      tone,
      chroma,
      temperature,
      mood_hints: [tone, temperature, chroma, contrast >= 0.22 ? "crisp" : "soft"],
      low_information: Math.min(W, H) < 8 || maxs.every((v, i) => v - mins[i] < 8),
    },
  }
}

function cutPalette(bins, n) {
  const mass = (box) => box.reduce((a, b) => a + b.count, 0)
  const boxes = [bins.sort((a, b) => a.code - b.code)]
  while (boxes.length < 6) {
    let best = 0,
      axis = 0,
      index = 0
    boxes.forEach((box, i) => {
      const count = mass(box)
      for (let k = 0; k < 3; k++) {
        let min = 32,
          max = -1
        for (const x of box) {
          min = Math.min(min, x.bucket[k])
          max = Math.max(max, x.bucket[k])
        }
        const weight = count * (max - min)
        if (weight > best) {
          best = weight
          axis = k
          index = i
        }
      }
    })
    if (!best) break
    const box = boxes.splice(index, 1)[0].sort((a, b) => a.bucket[axis] - b.bucket[axis])
    let half = mass(box) / 2,
      cut = 0
    while (half > 0 && cut < box.length - 1) half -= box[cut++].count
    boxes.push(box.slice(0, cut), box.slice(cut))
  }
  return boxes
    .map((box) => {
      const count = mass(box)
      const hex =
        "#" +
        [0, 1, 2]
          .map((i) =>
            Math.round(box.reduce((s, b) => s + b.rgb[i], 0) / count)
              .toString(16)
              .padStart(2, "0"),
          )
          .join("")
      return { hex, share: count / n }
    })
    .sort((a, b) => b.share - a.share)
}

function dot(a, b) {
  return a.reduce((s, v, i) => s + v * b[i], 0)
}
function encode(model, raw) {
  const x = raw.map((v, i) => (v - model.mean[i]) * model.scale[i])
  const norm = Math.max(1e-12, Math.sqrt(dot(x, x)))
  return x.map((v) => v / norm)
}

function predict(model, features, digest) {
  const { visual, raw } = features
  const x = encode(model, raw)
  const scores = model.head
    .map((v, i) => ({ label: model.labels[i], score: dot(v, x) }))
    .sort((a, b) => b.score - a.score)
  const cosine = (v) => Math.max(-1, Math.min(1, dot(v, x)))
  const similar = model.centers
    .map((v, i) => ({ label: model.labels[i], cosine: cosine(v) }))
    .sort((a, b) => b.cosine - a.cosine)
  const distances = model.vectors
    .map((v, i) => ({ ...model.works[i], cosine: cosine(v) }))
    .sort((a, b) => b.cosine - a.cosine)
  const blocked = new Set(
    distances.filter((w) => w.id === digest || w.cosine >= 0.9999).map((w) => w.group),
  )
  const results = []
  for (const w of distances) {
    if (blocked.has(w.group)) continue
    blocked.add(w.group)
    results.push({ id: w.id, label: w.label, cosine: w.cosine, accession: w.accession })
    if (results.length === 6) break
  }
  const evidence = scores[0].score - 0.5 * scores[1].score + distances[0].cosine
  const reason = visual.low_information
    ? "low_information"
    : scores[0].score <= 0 || scores[0].score - scores[1].score <= 1e-7
      ? "ambiguous"
      : evidence < model.threshold
        ? "below_threshold"
        : null
  return {
    engine: model.version,
    domain: model.domain,
    visual,
    manifest_sha256: model.manifest_sha256,
    status: reason ? "unknown" : "ranked",
    reason,
    score_type: "ridge_not_authorship_probability",
    threshold: model.threshold,
    evidence: visual.low_information ? null : evidence,
    candidates: reason ? [] : scores.slice(0, 5),
    similar_artists: visual.low_information ? [] : similar.slice(0, 3),
    similar_works: visual.low_information ? [] : results,
  }
}
