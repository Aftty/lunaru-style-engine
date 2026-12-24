// Compare actual image decoders + feature extraction on standard held-out prints and the local Commons pilot.
// Run only on the local test input produced by scripts/validate_gallery.py.
import { chromium } from "playwright-core"
import { readFile } from "node:fs/promises"
import { basename } from "node:path"
import assert from "node:assert/strict"

const [html, reference] = process.argv.slice(2)
const examples = JSON.parse(await readFile(reference, "utf8"))
const browser = await chromium.launch({ executablePath: process.env.CHROMIUM || "/usr/bin/chromium" })
try {
  const page = await browser.newPage({ offline: true })
  const errors = [],
    requests = []
  page.on("pageerror", (e) => errors.push(e.message))
  page.on("request", (req) => {
    if (req.url().startsWith("http")) requests.push(req.url())
  })
  page.setDefaultTimeout(5000)
  await page.setContent(await readFile(html, "utf8"))
  let decision = 0,
    candidates = 0,
    artists = 0,
    works = 0,
    maxEvidenceError = 0,
    maxVisualError = 0,
    palettes = 0
  const times = []
  for (const { file, expected } of examples) {
    assert.match(basename(file), /^(?:\d+\.\d+\.jpg|\d+\.png)$/)
    const start = performance.now()
    await page.setInputFiles("#file", file)
    await page.waitForFunction(
      (name) => document.getElementById("name").textContent === name,
      basename(file),
    )
    times.push(performance.now() - start)
    const result = await page.evaluate(() => current.result)
    assert.equal(result.manifest_sha256, expected.manifest_sha256)
    decision += result.status === expected.status
    candidates +=
      JSON.stringify(result.candidates.map((a) => a.label)) ===
      JSON.stringify(expected.candidates.map((a) => a.label))
    artists += result.similar_artists[0]?.label === expected.similar_artists[0]?.label
    works += result.similar_works[0]?.id === expected.similar_works[0]?.id
    palettes += result.visual.palette.every((v, i) => v.hex === expected.visual.palette[i]?.hex)
    maxEvidenceError = Math.max(maxEvidenceError, Math.abs(result.evidence - expected.evidence))
    for (const [k, v] of Object.entries(result.visual)) {
      if (typeof v === "number")
        maxVisualError = Math.max(maxVisualError, Math.abs(v - expected.visual[k]))
    }
  }
  times.sort((a, b) => a - b)
  const report = {
    browser: browser.version(),
    samples: examples.length,
    sameDecision: decision,
    sameCandidateOrder: candidates,
    sameNearestArtist: artists,
    sameNearestWork: works,
    samePalette: palettes,
    maxVisualError,
    maxEvidenceError,
    automationP50ms: times[Math.floor(times.length * 0.5)],
    automationP95ms: times[Math.floor(times.length * 0.95)],
    requests,
    errors,
  }
  console.log(JSON.stringify(report, null, 2))
  assert.deepEqual(errors, [])
  assert.deepEqual(requests, [])
  assert.equal(decision, examples.length)
  assert.equal(candidates, examples.length)
  assert.equal(works, examples.length)
  assert.equal(artists, examples.length)
  assert.ok(maxEvidenceError < 1e-5)
} finally {
  await browser.close()
}
