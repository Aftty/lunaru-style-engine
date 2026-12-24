// Real offline browser vs CPU acceptance check. Run from the repo with Python activated.
import assert from "node:assert/strict"
import { execFileSync } from "node:child_process"
import { readFile } from "node:fs/promises"
import { join } from "node:path"
import { chromium } from "playwright-core"

const [html, model, commons] = process.argv.slice(2)
const sample = join(commons, "9944351.png")
const reference = JSON.parse(
  execFileSync(
    process.env.PYTHON || "python",
    [
      "-c",
      `
import json, sys
from pathlib import Path
from lse.vision import Vision, read_image
v=Vision(Path(sys.argv[1]))
rgb,digest=read_image(Path(sys.argv[2]))
r=v.analyze_rgb(rgb,digest)
print(json.dumps(dict(r, vector=v.infer(rgb)[0].tolist(), sha256=v.info["sha256"])))
`,
      model,
      sample,
    ],
    { encoding: "utf8" },
  ),
)
const browser = await chromium.launch({ executablePath: process.env.CHROMIUM || "/usr/bin/chromium" })
const errors = [],
  requests = []
const result = { chromium: browser.version(), model_sha256: reference.sha256, widths: [320, 390, 1024] }
function maxDiff(a, b) {
  assert.equal(a.length, b.length)
  assert.ok(a.length > 0)
  return Math.max(...a.map((x, i) => Math.abs(x - b[i])))
}
try {
  const page = await browser.newPage({ offline: true })
  page.setDefaultTimeout(12000)
  page.on("pageerror", (e) => errors.push(e.message))
  page.on("request", (r) => {
    if (/^https?:/.test(r.url()) && r.url() !== "http://localhost/") requests.push(r.url())
  })
  await page.route("http://localhost/", (route) =>
    route.fulfill({ path: html, contentType: "text/html; charset=utf-8" }),
  )
  await page.goto("http://localhost/")
  const clickTab = (tab) => page.click('[data-tab="' + tab + '"]')
  const widths = async (tab) => {
    for (const width of result.widths) {
      await page.setViewportSize({ width, height: 844 })
      const overflow = await page.evaluate(() => document.body.scrollWidth - innerWidth)
      assert.ok(overflow <= 0, tab + " overflow " + overflow + " at " + width)
    }
  }
  const run = async () => {
    await page.setInputFiles("#file", sample)
    await page.waitForFunction(() => current?.result?.vision && current.result.vision.status !== "running")
    assert.ok(await page.evaluate(() => !!current.embedding), await page.locator("#visionInfo").textContent())
  }
  const start = performance.now()
  await run()
  result.first_analysis_ms = Math.round(performance.now() - start)
  const data = await page.evaluate(() => ({
    vision: current.result.vision,
    vector: current.embedding,
    tags: current.result.tags,
    regions: current.result.regions,
    sha256: safe.vision.sha256,
    optional: loaded,
  }))
  assert.equal(data.optional, false)
  assert.equal(data.sha256, reference.sha256)
  assert.equal(data.vision.status, reference.status)
  assert.equal(data.vision.model, "LSE Vision 3")
  assert.deepEqual(data.tags, reference.tags)
  assert.deepEqual(Object.keys(data.regions), ["top", "middle", "bottom", "center"])
  assert.deepEqual(
    data.vision.related.map((x) => x.id),
    reference.related.map((x) => x.id),
  )
  result.dimensions = data.vector.length
  result.embedding_max_error = maxDiff(data.vector, reference.vector)
  if (reference.nearest_control != null)
    result.control_error = Math.abs(reference.nearest_control - data.vision.nearest_control)
  result.metric_error = Math.abs(data.vision.confidence_metric - reference.confidence_metric)
  result.neighbours_max_error = maxDiff(
    data.vision.related.map((x) => x.similarity),
    reference.related.map((x) => x.similarity),
  )
  result.region_max_error = Math.max(
    ...Object.keys(reference.regions).flatMap((k) =>
      Object.entries(reference.regions[k]).map(([field, value]) => Math.abs(data.regions[k][field] - value)),
    ),
  )
  for (const [key, v] of Object.entries(result)) if (key.endsWith("error")) assert.ok(v < 1e-4, key + " " + v)
  await clickTab("ranking")
  await page.click("#visionRelated summary")
  assert.equal(await page.locator("#visionWorks a").count(), 5)
  await widths("ranking")
  await clickTab("profile")
  assert.equal(await page.locator("#localMaps .zone").count(), 4)
  assert.equal(await page.locator("#localMaps .zone i").count(), 12)
  await page.click("#tiles summary")
  await page.locator("#zonePicker button").nth(8).click()
  const region = await page.evaluate(() => current.result.selected_region)
  assert.equal(region.column, 3)
  assert.equal(region.row, 3)
  assert.ok(Number.isFinite(region.dark_ridges))
  result.detail_regions = await page.locator("#zonePicker button").count()
  await widths("profile")
  await page.setInputFiles("#second", sample)
  await page.waitForFunction(() => Number.isFinite(current.result.comparison?.vision_cosine))
  result.identical_cosine = await page.evaluate(() => current.result.comparison.vision_cosine)
  assert.ok(Math.abs(result.identical_cosine - 1) < 1e-4)
  await widths("pair")
  await clickTab("draft")
  assert.equal(await page.locator("#descriptors button").count(), reference.tags.length)
  await page.locator("#pickArtists button").first().click()
  await page.fill("#manualTag", "tyson_tan")
  await page.click("#addArtist")
  assert.equal(await page.locator("#mix input").count(), 2)
  await page.locator("#mix input").first().press("ArrowRight")
  await page.fill("#extraTerms", "sky, night, sky")
  await page.fill("#negative", "blur")
  const positive = () => page.inputValue("#positive")
  assert.ok((await positive()).includes("(artist:kasuga \\(kasuga39\\):1.1)"))
  assert.ok((await positive()).includes("artist:tyson tan"))
  assert.ok((await positive()).endsWith("sky, night"))
  await page.selectOption("#vFormat", "nai")
  const saved = await positive()
  assert.ok(saved.includes("1.1::kasuga (kasuga39)::"))
  await page.click("#pinResult")
  assert.equal(await page.locator("#shelf button").count(), 1)
  await widths("draft")
  const dl = page.waitForEvent("download")
  await page.click("#save")
  const exported = JSON.parse(await readFile(await (await dl).path(), "utf8"))
  assert.equal(exported.vision.status, reference.status)
  assert.deepEqual(exported.regions, data.regions)
  assert.equal(exported.prompt.positive, saved)
  assert.equal(exported.prompt.draft.negative.nai, "blur")
  assert.equal(exported.prompt.draft.artists[0].weight, 1.1)
  await page.reload()
  await run()
  await clickTab("draft")
  await page.click("#shelf button")
  assert.equal(await positive(), saved)
  assert.equal(await page.inputValue("#negative"), "blur")
  page.once("dialog", (dialog) => dialog.accept())
  await page.click("#clearShelf")
  await page.waitForFunction(() => !$("shelf").children.length)
  assert.deepEqual(errors, [])
  assert.deepEqual(requests, [])
  Object.assign(result, {
    regions: 4,
    features_per_region: 6,
    tags: data.tags.length,
    related: data.vision.related.length,
    weighted_artists: 2,
    prompt_formats: 2,
    export: true,
    history_restored: true,
    history_deleted: true,
    external_http_requests: requests.length,
  })
  console.log(JSON.stringify(result, null, 2))
} finally {
  await browser.close()
}
