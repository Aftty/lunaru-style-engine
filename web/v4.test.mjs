import { chromium } from "playwright-core"
import { readFile } from "node:fs/promises"
import { join } from "node:path"
import assert from "node:assert/strict"
const [html, root, report = "reports/v4-eval.json", screens] = process.argv.slice(2)
const ledger = JSON.parse(await readFile(join(root, "manifest.json")))
const images = new Map([...ledger.images, ...ledger.transfer_test].map((r) => [r.sha256, r.file]))
const reference = JSON.parse(await readFile(report))
const browser = await chromium.launch({ executablePath: process.env.CHROMIUM || "/usr/bin/chromium" })
const page = await browser.newPage({ offline: true, viewport: { width: 390, height: 844 } })
const errors = [],
  requests = []
page.on("request", (r) => {
  if (/^http/.test(r.url()) && r.url() !== "http://localhost/") requests.push(r.url())
})
page.on("pageerror", (e) => {
  errors.push(e.message)
  console.error(e.message)
})
page.setDefaultTimeout(8000)
const load = async (file) => {
  await page.setInputFiles("#file", join(root, file))
  await page.waitForFunction((name) => current?.name === name && current.result.status !== "running", file)
  return page.evaluate(() => ({
    status: current.result.status,
    v: current.result.vision,
    z: current.embedding?.length,
  }))
}
try {
  await page.route("http://localhost/", (route) =>
    route.fulfill({ path: html, contentType: "text/html; charset=utf-8" }),
  )
  await page.goto("http://localhost/")
  const info = await page.evaluate(() => ({
    model: safe.vision.sha256,
    external: !!(
      safe.weights ||
      safe.worker ||
      safe.classes ||
      safe.print_guard ||
      safe.exact ||
      safe.vision.controls
    ),
    names: trained,
    ref: safe.vision.works[0].id,
  }))
  assert.equal(info.external, false)
  assert.equal(info.model, reference.model)
  const results = { chromium: browser.version(), ...info, checked: 0, mismatch: [], max_metric_error: 0 }
  const times = []
  for (const r of reference.predictions) {
    const start = performance.now()
    const actual = await load(images.get(r.sha256))
    times.push(Math.round(performance.now() - start))
    assert.equal(actual.z, 553, JSON.stringify(actual))
    if ((actual.v.candidates[0]?.tag ?? null) !== r.shown || r.status !== actual.status)
      results.mismatch.push(r.sha256)
    results.max_metric_error = Math.max(
      results.max_metric_error,
      Math.abs(actual.v.confidence_metric - r.metric),
    )
    results.checked++
  }
  results.first_ms = times.shift()
  results.median_ms = times.sort((a, b) => a - b)[Math.floor(times.length / 2)]
  const sample = images.get(info.ref)
  const pred = await load(sample)
  assert.equal(pred.status, "ranked")
  assert.equal(pred.v.training_file, true)
  assert.ok(pred.v.candidates[0].url.startsWith("https://safebooru.donmai.us/posts?"))
  assert.ok(pred.v.related.every((x) => x.id !== info.ref))
  await page.fill("#tagQuery", "tyson_tan")
  assert.equal(await page.locator("#tagList a").first().textContent(), "tyson_tan")
  await page.click("#myArtists summary")
  await page.fill("#enrolTag", "kasuga_(kasuga39)")
  await page.fill("#enrolSource", "Wikimedia Commons · Kasuga · CC BY-SA 3.0")
  await page.click("#enrol")
  assert.equal(await page.evaluate(() => readProfiles().length), 0)
  await page.check("#enrolConsent")
  await page.click("#enrol")
  assert.equal(await page.evaluate(() => readProfiles().length), 1)
  await page.check("#enrolConsent")
  await page.click("#enrol")
  assert.equal(await page.evaluate(() => readProfiles().length), 1)
  await page.reload()
  await load(images.get(reference.predictions[0].sha256))
  await page.click("#myArtists summary")
  assert.match(await page.locator("#profiles").textContent(), /유사도/)
  page.once("dialog", (d) => d.accept())
  await page.click("#eraseArtists")
  assert.equal(await page.evaluate(() => readProfiles().length), 0)
  await load(sample)
  await page.click("#myArtists summary")
  if (screens) {
    await page.locator("#visionBox").scrollIntoViewIfNeeded()
    await page.screenshot({ path: join(screens, "v4-screen.png") })
  }
  for (const tab of ["ranking", "profile", "draft"]) {
    await page.click('[data-tab="' + tab + '"]')
    if (tab === "profile") {
      await page.click("#tiles summary")
      await page.locator("#zonePicker button").nth(1).click()
      assert.equal(await page.evaluate(() => current.result.selected_region.column), 2)
    }
    if (tab === "draft") {
      await page.locator("#pickArtists button").first().click()
      await page.selectOption("#vFormat", "nai")
      assert.match(await page.inputValue("#positive"), /kasuga/)
      await page.click("#pinResult")
      assert.equal(await page.locator("#shelf button").count(), 1)
    }
    for (const width of [320, 390, 1024]) {
      await page.setViewportSize({ width, height: 844 })
      assert.ok(await page.evaluate(() => document.body.scrollWidth <= innerWidth), tab + width)
    }
  }
  const pending = page.waitForEvent("download")
  await page.click("#save")
  const download = JSON.parse(await readFile(await (await pending).path()))
  assert.equal(download.candidates[0].tag, pred.v.candidates[0].tag)
  assert.equal(download.vision.status, "ranked")
  assert.equal(download.prompt.draft.format, "nai")
  await page.setInputFiles("#file", {
    name: "broken.png",
    mimeType: "image/png",
    buffer: Buffer.from("bad input"),
  })
  await page.locator("#error").waitFor({ state: "visible" })
  assert.deepEqual(errors, [])
  assert.deepEqual(requests, [])
  console.log(
    JSON.stringify(
      {
        ...results,
        requests,
        errors,
        profile_gate: true,
        profile_persist_delete: true,
        regions_prompt_json: true,
        invalid_rejected: true,
      },
      null,
      2,
    ),
  )
  assert.deepEqual(results.mismatch, [])
} finally {
  await browser.close()
}
