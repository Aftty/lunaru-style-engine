// Offline acceptance checks using real files and the optional pinned model.
import { chromium } from "playwright-core"
import { readFile, stat } from "node:fs/promises"

import { join, basename } from "node:path"
import assert from "node:assert/strict"

const [html, commons, weights, screens] = process.argv.slice(2)
const browser = await chromium.launch({ executablePath: process.env.CHROMIUM || "/usr/bin/chromium" })
const page = await browser.newPage({ offline: true })
const errors = [],
  requests = []
page.on("pageerror", (e) => {
  console.error(e.message)
  errors.push(e.message)
})
page.on("request", (r) => {
  if (/^https?:/.test(r.url()) && r.url() !== "http://localhost/") requests.push(r.url())
})
page.on("console", (m) => {
  if (["error", "warning"].includes(m.type())) console.error(m.text().slice(0, 180))
})
page.setDefaultTimeout(7000)
try {
  await page.route("http://localhost/", (route) =>
    route.fulfill({ path: html, contentType: "text/html; charset=utf-8" }),
  )
  await page.goto("http://localhost/")
  const summary = { chromium: browser.version(), requests, errors, exact: 0 }
  const dan = await page.evaluate(() => safe.source === "https://danbooru.donmai.us/tags")
  const capture = async (name) => {
    if (screens) await page.screenshot({ path: join(screens, name + ".png"), fullPage: true })
  }
  const widths = [320, 390, 768, 1024, 1350]
  const check = async () => {
    for (const width of widths) {
      await page.setViewportSize({ width, height: 844 })
      assert.ok(await page.evaluate(() => document.body.scrollWidth <= innerWidth), "overflow at " + width)
      if (width === 390) await capture("mobile")
    }
  }
  if (dan) {
    const alias = await page.evaluate(() => Object.entries(safe.aliases)[0])
    if (alias) {
      await page.fill("#tagQuery", alias[0])
      const tags = await page.locator("#tagList a").allTextContents()
      assert.equal(tags[0], alias[1])
      assert.equal(new Set(tags).size, tags.length)
    }
  }
  await page.fill("#tagQuery", "kasuga_(kasuga39)")
  assert.equal(await page.locator("#tagList a").first().textContent(), "kasuga_(kasuga39)")
  const url = new URL(await page.locator("#tagList a").first().getAttribute("href"))
  assert.equal(
    url.href.split("?")[0],
    dan ? "https://danbooru.donmai.us/posts" : "https://safebooru.donmai.us/posts",
  )
  assert.equal(url.searchParams.get("tags"), "kasuga_(kasuga39) rating:g")
  // Intercept only in this isolated test context. Never write the system clipboard.
  await page.evaluate(() =>
    Object.defineProperty(navigator, "clipboard", {
      value: {
        writeText: async (text) => {
          window.copied = text
        },
      },
    }),
  )
  await page.locator("#tagList button").first().click()
  assert.equal(await page.evaluate(() => window.copied), "kasuga_(kasuga39)")
  await check()
  await capture("desktop")
  await page.fill("#tagQuery", "")
  const posts = JSON.parse(await readFile("lse/safebooru.json", "utf8")).posts
  for (const post of posts) {
    const file = join(commons, post.post_id + ".png")
    await page.setInputFiles("#file", file)
    await page.waitForFunction((n) => document.getElementById("name").textContent === n, basename(file))
    const result = await page.evaluate(() => current.result)
    assert.equal(result.status, "exact_post")
    assert.equal(result.candidates[0].post_id, post.post_id)
    assert.equal(result.candidates[0].post_url, post.url)
    assert.equal(result.candidates[0].tag_id, 1433142)
    assert.ok(!("score" in result.candidates[0]))
    summary.exact++
  }
  await check()
  await page.click('[data-tab="profile"]')
  assert.ok(await page.isVisible("#swatches"))
  await page.click('[data-tab="pair"]')
  await page.setInputFiles("#second", join(commons, posts.at(-1).post_id + ".png"))
  await page.waitForFunction(() => document.querySelector("#similarity").textContent === "1.000")
  await page.click('[data-tab="ranking"]')
  await page.setInputFiles("#file", "data/prints/1948.306.jpg")
  await page.waitForFunction(() => current.result.reason === "model_required")
  assert.equal(await page.locator("#candidates a").count(), 0)
  await page.setInputFiles("#weights", {
    name: "bad.onnx",
    mimeType: "application/octet-stream",
    buffer: Buffer.from([1]),
  })
  await page.waitForFunction(() => document.querySelector("#modelState").textContent.includes("크기"))
  if (weights && weights !== "-") {
    const bytes = (await stat(weights)).size
    const precision = await page.evaluate(
      (n) => Object.entries(safe.weights ?? {}).find(([, spec]) => spec.size === n)?.[0],
      bytes,
    )
    const cpu = dan ? (precision ? "v3-" + precision : "dev4-cpu") : "dev3-cpu"
    const { reference, model_sha256 } = JSON.parse(await readFile("reports/" + cpu + ".json", "utf8"))
    if (precision && dan)
      assert.equal(model_sha256, await page.evaluate((p) => safe.weights[p].sha256, precision))
    summary.cpu_diffs = {}
    async function compareCPU(name) {
      const actual = await page.evaluate(() => {
        const logits = current.logits
        const id = logits.reduce((best, v, i) => (v > logits[best] ? i : best), 0)
        return { class_id: id, score: 1 / logits.reduce((n, v) => n + Math.exp(v - logits[id]), 0) }
      })
      const diff = Math.abs(reference[name].score - actual.score)
      console.error(name, actual, "absolute error", diff)
      assert.equal(actual.class_id, reference[name].class_id)
      assert.ok(diff < 0.001)
      summary.cpu_diffs[name] = diff
    }
    const start = performance.now()
    await page.setInputFiles("#weights", weights)
    await page.waitForFunction(() => loaded || !runner, null, { timeout: 150000 })
    assert.ok(await page.evaluate(() => loaded), await page.locator("#modelState").textContent())
    summary.session_ms = Math.round(performance.now() - start)
    await page.waitForFunction(() => current.result.status !== "running", null, { timeout: 90000 })
    summary.printReason = await page.evaluate(() => current.result.reason)
    if (dan && reference["1948.306.jpg"].print_guard) assert.equal(summary.printReason, "print_reference")
    assert.ok(await page.evaluate(() => !!current.logits))
    await compareCPU("1948.306.jpg")
    // A re-encoded PNG must go through the model, not the exact-post lookup.
    await page.setInputFiles("#file", join(commons, "9944351.png"))
    await page.waitForFunction(() => current.result.status === "exact_post")
    const t = performance.now()
    await page.evaluate(async () => {
      const art = document.getElementById("art")
      await art.decode()
      const canvas = document.createElement("canvas")
      canvas.width = art.naturalWidth
      canvas.height = art.naturalHeight
      canvas.getContext("2d").drawImage(art, 0, 0)
      const blob = await new Promise((resolve) => canvas.toBlob(resolve))
      await openPicture(new File([blob], "reencoded.png", { type: "image/png" }))
    })
    await page.waitForFunction(() => current.result.status !== "running", null, { timeout: 90000 })
    summary.warm_image_ms = Math.round(performance.now() - t)
    assert.ok(await page.evaluate(() => !!current.logits), await page.locator("#modelState").textContent())
    await compareCPU("9944351.png")
    if (dan) await page.selectOption("#cutoff", "0")
    const top = await page.evaluate(() => current.result.candidates[0])
    assert.equal(top.tag, "kasuga_(kasuga39)")
    await page.selectOption("#cutoff", "0.25")
    assert.equal(
      await page.evaluate(() => current.result.reason),
      top.score >= 0.25 ? null : "no_clear_match",
    )
    await page.selectOption("#cutoff", "0")
    const dl = page.waitForEvent("download")
    await page.click("#save")
    const exported = JSON.parse(await readFile(await (await dl).path(), "utf8"))
    assert.equal(
      exported.score_type,
      dan ? "artist_softmax_not_authorship_probability" : "softmax_not_authorship_probability",
    )
    if (dan) assert.equal(exported.views, 2)
    assert.equal(exported.candidates[0].class_id, 14315)
    assert.equal(exported.candidates[0].tag_id, 1433142)
    assert.equal(exported.candidates[0].tag, "kasuga_(kasuga39)")
    if (precision) {
      summary.runtime = exported.runtime
      assert.equal(summary.runtime.precision, precision)
      if (dan) {
        assert.equal(exported.agreement_only, false)
        assert.equal(exported.view_candidates.center.tag_id, 1433142)
        assert.equal(exported.view_candidates.full.tag_id, 1433142)
        await page.check("#agreementOnly")
        assert.equal(await page.evaluate(() => current.result.agreement_only), true)
        assert.equal(await page.evaluate(() => current.result.status), "ranked")
      }
    }
    summary.status = exported.status
    summary.reason = exported.reason
    summary.top = exported.candidates[0] || null
    await page.setViewportSize({ width: 390, height: 844 })
    await capture("ranked")
    await page.click("#chooseModel")
    assert.equal(await page.locator("#candidates a").count(), 0)
  }
  assert.deepEqual(requests, [])
  assert.deepEqual(errors, [])
  console.log(JSON.stringify(summary, null, 2))
} finally {
  await browser.close()
}
