// Acceptance suite for a built, offline V5 release and real, pinned model.
// Provide the relevant CPU report (mobile.lse5 uses the int8.onnx reference).
import assert from "node:assert/strict"
import { readFile } from "node:fs/promises"
import { join } from "node:path"
import { chromium } from "playwright-core"
const [html, weights, folder, cpu, screens] = process.argv.slice(2)
const read = async (path) => JSON.parse(await readFile(path, "utf8"))
const ledger = await read(join(folder, "manifest.json"))
const { predictions, coverage } = await read(cpu)
const files = new Map([...ledger.images, ...ledger.transfer_test].map((x) => [x.sha256, x.file]))
const sample = (i) => join(folder, files.get(predictions[i].sha256))
const browser = await chromium.launch({ executablePath: process.env.CHROMIUM || "/usr/bin/chromium" })
const report = {
  chromium: browser.version(),
  requests: [],
  errors: [],
  widths: [320, 360, 390, 768, 1200],
  results: [],
}
try {
  const page = await browser.newPage({
    offline: true,
    viewport: { width: 390, height: 844 },
    hasTouch: true,
    isMobile: true,
  })
  page.setDefaultTimeout(60000)
  page.on("pageerror", (e) => {
    report.errors.push(e.message)
    console.error(e)
  })
  page.on("request", (r) => {
    if (/^https?:/.test(r.url()) && r.url() !== "http://localhost/") report.requests.push(r.url())
  })
  await page.route("http://localhost/", (route) =>
    route.fulfill({ path: html, contentType: "text/html; charset=utf-8" }),
  )
  await page.goto("http://localhost/")
  const widths = async () => {
    for (const width of report.widths) {
      await page.setViewportSize({ width, height: 844 })
      assert.equal(
        await page.evaluate(() => document.body.scrollWidth <= innerWidth),
        true,
        "overflow " + width,
      )
    }
    await page.setViewportSize({ width: 390, height: 844 })
  }
  const state = () => page.evaluate(() => current?.result)
  const done = () =>
    page.waitForFunction(() => current && !["model_required", "computing"].includes(current.result.reason))
  const load = async () => {
    await page.waitForFunction(() => loaded || !runner)
    assert.ok(await page.evaluate(() => loaded), await page.textContent("#modelState"))
  }
  const row = async (i, mode) => {
    await done()
    const r = await state()
    const expected = predictions[i][mode]
    const actual = r.candidates.map((x) => x.tag)
    const entry = {
      index: i,
      mode,
      ms: r.elapsed_ms,
      first: actual[0] ?? null,
      first_match: (actual[0] ?? null) === (expected[0] ?? null),
      order_match: JSON.stringify(actual) === JSON.stringify(expected),
      score_delta: actual.length ? Math.abs(r.candidates[0].score - predictions[i][mode + "_peak"]) : null,
    }
    report.results.push(entry)
    assert.equal(r.mode, mode, JSON.stringify(r).slice(-500))
    assert.equal(r.views, mode === "fast" ? 1 : 2)
    assert.equal(r.coverage.artist_tags, 39027)
    assert.ok(
      r.candidates.every((c) => c.url.startsWith("https://danbooru.donmai.us/posts?") && c.tag_id > 0),
    )
    return r
  }
  const first = await page.evaluate(() => ({
    classes: safe.classes.length,
    tags: groups5.size,
    missing: safe.classes.filter((v) => v === null).length,
    shortcut: !!safe.exact,
    guard: !!safe.print_guard,
    precision: !!safe.weights.mobile,
  }))
  assert.deepEqual(first, {
    classes: coverage.outputs,
    tags: 39027,
    missing: 200,
    shortcut: false,
    guard: false,
    precision: true,
  })
  await widths()
  if (screens) await page.screenshot({ path: join(screens, "open.png") })
  await page.setInputFiles("#file", sample(0))
  await page.waitForFunction(() => current?.result.reason === "model_required")
  assert.deepEqual((await state()).candidates, [])
  await page.setInputFiles("#weights", sample(0))
  assert.match(await page.textContent("#modelState"), /크기/)
  await page.check("#rememberModel")
  const start = performance.now()
  await page.setInputFiles("#weights", weights)
  await load()
  report.load_ms = Math.round(performance.now() - start)
  report.runtime = await page.evaluate(() => runner.mode)
  const r = await row(0, "fast")
  assert.equal(r.candidates[0].tag, predictions[0].fast[0])
  await widths()
  if (screens) await page.screenshot({ path: join(screens, "rank.png"), fullPage: true })
  await page.selectOption("#topk", "1")
  assert.equal((await state()).candidates.length, 1)
  await page.selectOption("#topk", "25")
  assert.ok((await state()).candidates.length > 15)
  const cutoff = async (x) => {
    await page.fill("#cutoff", x)
    await page.locator("#cutoff").blur()
  }
  await cutoff("1")
  assert.equal((await state()).status, "unknown")
  await cutoff("0")
  await page.selectOption("#topk", "5")
  assert.deepEqual((await state()).candidates, r.candidates)
  await page.selectOption("#mode", "balanced")
  await row(0, "balanced")
  await page.selectOption("#mode", "strict")
  assert.equal((await row(0, "strict")).reason, "view_disagreement")
  await page.selectOption("#mode", "balanced")
  for (const i of [1, 12, 21, 24]) {
    await page.setInputFiles("#file", sample(i))
    await page.waitForFunction((name) => current?.name === name, files.get(predictions[i].sha256))
    await row(i, "balanced")
  }
  await page.selectOption("#mode", "fast")
  await row(24, "fast")
  for (const i of [1, 12, 21]) {
    await page.setInputFiles("#file", sample(i))
    await page.waitForFunction((name) => current?.name === name, files.get(predictions[i].sha256))
    await row(i, "fast")
  }
  await page.click("#editTags")
  await page.locator("#pickArtists button").first().click()
  await page.click("#pinResult")
  await widths()
  assert.equal(await page.locator("#shelf button").count(), 1)
  const save = page.waitForEvent("download")
  await page.click("#save")
  const result = await read(await (await save).path())
  assert.equal(result.prompt.draft.artists[0].name, result.candidates[0].tag)
  await page.click('[data-tab="profile"]')
  await page.click("#tiles summary")
  await page.locator("#zonePicker button").nth(4).click()
  assert.equal((await state()).selected_region.column, 2)
  await widths()
  await page.click('[data-tab="ranking"]')
  await page.fill("#tagQuery", "tyson_tan")
  assert.equal(await page.locator("#tagList a").first().textContent(), "tyson_tan")
  await page.waitForFunction(() => !$("forgetModel").hidden && !$("forgetModel").disabled)
  await page.reload()
  await page.waitForFunction(() => loaded)
  assert.deepEqual(await page.evaluate(() => runner.mode), report.runtime)
  await page.click("#forgetModel")
  await page.waitForFunction(() => $("forgetModel").hidden)
  assert.equal(await page.evaluate(() => weightCache("get")), undefined)
  await page.click("#chooseModel")
  assert.equal(await page.evaluate(() => !!runner), false)
  await page.setInputFiles("#file", { name: "bad.png", mimeType: "image/png", buffer: Buffer.from("bad") })
  await page.locator("#error").waitFor({ state: "visible" })
  report.cache_reload_delete = report.invalid_input = report.prompt_export = report.local_region = true
  console.log(JSON.stringify(report, null, 2))
  assert.deepEqual(report.requests, [])
  assert.deepEqual(report.errors, [])
  assert.ok(report.results.every((x) => x.first_match && x.order_match))
} finally {
  await browser.close()
}
