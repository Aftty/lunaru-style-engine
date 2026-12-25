// IndexedDB and recovery acceptance test. Uses only a new, temporary browser context.
import { chromium } from "playwright-core"
import assert from "node:assert/strict"
import { stat } from "node:fs/promises"

const [html, weights] = process.argv.slice(2)
const size = (await stat(weights)).size
const browser = await chromium.launch({ executablePath: process.env.CHROMIUM || "/usr/bin/chromium" })
const errors = []
const report = { chromium: browser.version() }
try {
  const page = await browser.newPage({ offline: true })
  page.setDefaultTimeout(90000)
  page.on("pageerror", (e) => errors.push(e.message))
  page.on("request", (r) => {
    if (/^https?:/.test(r.url()) && r.url() !== "http://localhost/") errors.push(r.url())
  })
  await page.route("http://localhost/", (route) =>
    route.fulfill({ path: html, contentType: "text/html; charset=utf-8" }),
  )
  await page.goto("http://localhost/")
  assert.equal(await page.isChecked("#rememberModel"), false)
  assert.equal(await page.evaluate(() => weightCache("get")), undefined)
  // Inject an initialization failure into just the isolated GPU worker for this test.
  // The retry must load the unmodified model through the real WASM path.
  await page.evaluate(() => {
    safe.worker = safe.worker
      .replace("await probe(data.mobile)", "true")
      .replace(
        "if (data.file) return setup(data)",
        'if (data.gpu) throw Error("test GPU failure"); if (data.file) return setup(data)',
      )
  })
  await page.check("#rememberModel")
  await page.setInputFiles("#weights", weights)
  await page.waitForFunction(() => loaded || !runner)
  assert.ok(await page.evaluate(() => loaded), await page.locator("#modelState").textContent())
  report.simulated_gpu_error = await page.evaluate(() => runner.mode)
  assert.equal(report.simulated_gpu_error.provider, "wasm")
  assert.equal(report.simulated_gpu_error.fallback, true)
  await page.waitForFunction(() => !$("forgetModel").hidden && !$("forgetModel").disabled)
  report.cache_bytes = await page.evaluate(async () => (await weightCache("get")).size)
  assert.equal(report.cache_bytes, size)
  await page.reload()
  await page.waitForFunction(() => loaded)
  report.reloaded = await page.evaluate(() => runner.mode)
  assert.equal(report.reloaded.precision, report.simulated_gpu_error.precision)
  // Evaluate the strict-mode transition with controlled, disagreeing inputs only.
  report.disagreement = await page.evaluate(() => {
    const first = safe.classes.findIndex(Boolean)
    const other = safe.classes.findIndex((t) => t && t !== safe.classes[first])
    const visual = { low_information: false }
    const logits = new Float32Array(safe.classes.length)
    logits[first] = 20
    const changed = logits.slice()
    changed[other] = 21
    current = {
      result: safeResult(visual),
      vector: new Float64Array(300),
      started: 0,
      completed: 1,
      logits,
      viewWinners: [viewWinner(logits), viewWinner(changed)],
    }
    // Restrict this unit check to ranking. No user-file event or real inference is simulated.
    globalThis.v3Refresh = undefined
    if (safe.v5) {
      current.result.runtime = runner.mode
      $("mode").value = "balanced"
    } else $("agreementOnly").checked = false
    applyScores()
    const before = current.result.status
    if (safe.v5) $("mode").value = "strict"
    else $("agreementOnly").checked = true
    applyScores()
    return { before, held: current.result.reason, candidates: current.result.candidates.length }
  })
  assert.deepEqual(report.disagreement, { before: "ranked", held: "view_disagreement", candidates: 0 })
  await page.click("#forgetModel")
  await page.waitForFunction(() => $("forgetModel").hidden)
  assert.equal(await page.evaluate(() => weightCache("get")), undefined)
  await page.reload()
  assert.equal(await page.evaluate(() => weightCache("get")), undefined)
  assert.equal(await page.evaluate(() => !!runner), false)
  report.deleted = true
  // A same-size corrupt file must never be cached.
  await page.check("#rememberModel")
  await page.check("#forceWasm")
  await page.evaluate((n) => loadModel(new Blob([new Uint8Array(n)])), size)
  await page.waitForFunction(() => !runner)
  assert.match(await page.locator("#modelState").textContent(), /해시/)
  assert.equal(await page.evaluate(() => weightCache("get")), undefined)
  report.rejected_corrupt = true
  assert.deepEqual(errors, [])
  console.log(JSON.stringify(report, null, 2))
} finally {
  await browser.close()
}
