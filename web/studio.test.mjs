import { chromium } from "playwright-core"
import { readFile } from "node:fs/promises"
import assert from "node:assert/strict"

// Run against a locally generated CMA studio. No web server or external assets.
const [html, dir] = process.argv.slice(2)
const browser = await chromium.launch({ executablePath: process.env.CHROMIUM || "/usr/bin/chromium" })
try {
  const page = await browser.newPage({ viewport: { width: 1350, height: 920 }, offline: true })
  const errors = [],
    requests = []
  page.on("pageerror", (e) => errors.push(e.message))
  page.on("request", (r) => {
    if (r.url().startsWith("http")) requests.push(r.url())
  })
  page.setDefaultTimeout(5000)
  await page.setContent(await readFile(html, "utf8"))
  await page.waitForSelector("#art:not([hidden])")
  const screenshot = async (name) => {
    if (dir) await page.screenshot({ path: dir + "/" + name + ".png", fullPage: true })
  }
  await screenshot("desktop")
  for (const width of [320, 390, 768, 1024, 1350]) {
    await page.setViewportSize({ width, height: 844 })
    assert.ok(await page.evaluate(() => document.body.scrollWidth <= innerWidth))
    if (width === 390) await screenshot("mobile")
  }
  assert.equal(await page.locator("#matches button").count(), 6)
  await page.click("#zoom")
  assert.equal(await page.locator("#viewer").isVisible(), true)
  await page.keyboard.press("Escape")
  await page.click("#matches button")
  assert.equal(await page.locator("#comparison").isVisible(), true)
  await page.click("[data-list=artists]")
  assert.equal(await page.locator("#matches .artist").count(), 3)
  await page.click("[data-tab=ranking]")
  await screenshot("ranking")
  await page.click("#samples button:nth-child(2)")
  await page.waitForFunction(
    () => document.querySelector("#samples button:nth-child(2)").getAttribute("aria-pressed") === "true",
  )
  await page.setInputFiles("#file", {
    name: "bad.jpg",
    mimeType: "image/jpeg",
    buffer: Buffer.from("broken"),
  })
  await page.waitForSelector("#error:not([hidden])")
  await page.setInputFiles("#file", "data/prints/1948.306.jpg")
  await page.waitForFunction(() => document.querySelector("#name").textContent === "1948.306.jpg")
  await page.setInputFiles("#second", "data/prints/1948.306.jpg")
  await page.waitForFunction(() => document.querySelector("#similarity").textContent === "1.000")
  const download = page.waitForEvent("download")
  await page.click("#save")
  const result = JSON.parse(await readFile(await (await download).path(), "utf8"))
  assert.equal(result.visual.width, 900)
  assert.ok(Math.abs(result.comparison.style_cosine - 1) < 1e-6)
  assert.equal(result.similar_works.length, 6)
  assert.deepEqual(errors, [])
  assert.deepEqual(requests, [])
  console.log(
    JSON.stringify({
      chromium: browser.version(),
      widths: [320, 390, 768, 1024, 1350],
      requests,
      errors,
      status: result.status,
      cosine: result.comparison.style_cosine,
      visual: result.visual,
    }),
  )
} finally {
  await browser.close()
}
