import { chromium } from "playwright-core"
import { readFile } from "node:fs/promises"
import assert from "node:assert/strict"
// Linux only. Read high-water marks of the renderers created by each test browser.
// Serve the extracted mobile ZIP over loopback. Supply the ONNX folder separately.
const [url, extracted, models, images] = process.argv.slice(2)
if (new URL(url).origin !== "http://127.0.0.1:" + new URL(url).port)
  throw Error("Use a loopback URL with explicit port")
const result = []
for (const label of ["mobile", "int8", "fp16"]) {
  const browser = await chromium.launch({ executablePath: process.env.CHROMIUM || "/usr/bin/chromium" })
  try {
    const page = await browser.newPage({ viewport: { width: 390, height: 844 } })
    page.setDefaultTimeout(100000)
    const dev = await browser.newBrowserCDPSession()
    async function usage() {
      const { processInfo } = await dev.send("SystemInfo.getProcessInfo")
      const peaks = []
      for (const { id, type } of processInfo)
        if (type === "renderer") {
          try {
            const status = await readFile("/proc/" + id + "/status", "utf8")
            peaks.push(+status.match(/VmHWM:\s+(\d+)/)[1])
          } catch {}
        }
      assert.ok(peaks.length, "No renderer memory readings")
      return Math.max(...peaks)
    }
    const failures = []
    page.on("pageerror", (e) => failures.push(e.message))
    page.on("request", (r) => {
      if (/^http/.test(r.url()) && !r.url().startsWith(url)) failures.push(r.url())
    })
    await page.goto(url)
    const before = await usage()
    await page.check("#forceWasm")
    const model = label === "mobile" ? extracted + "/mobile.lse5" : models + "/" + label + ".onnx"
    const start = performance.now()
    await page.setInputFiles("#weights", model)
    await page.waitForFunction(() => loaded || !runner)
    assert.ok(await page.evaluate(() => loaded), await page.innerText("#modelState"))
    const init = Math.round(performance.now() - start)
    const afterLoad = await usage()
    await page.setInputFiles("#file", images + "/9944351.png")
    await page.waitForFunction(() => current && current.result.status !== "running")
    const res = await page.evaluate(() => ({
      status: current.result.status,
      top: current.result.candidates[0]?.tag,
      ms: current.result.elapsed_ms,
      runtime: current.result.runtime,
    }))
    assert.equal(res.status, "ranked")
    assert.equal(res.runtime.precision, label)
    const cpu = JSON.parse(
      await readFile("reports/v5-" + (label === "mobile" ? "int8" : label) + ".json", "utf8"),
    )
    assert.equal(res.top, cpu.predictions[11].fast[0])
    assert.deepEqual(failures, [])
    result.push({
      chromium: browser.version(),
      ...res,
      initialization_ms: init,
      highest_renderer_hwm_kib: [before, afterLoad, await usage()],
    })
  } finally {
    await browser.close()
  }
}
console.log(JSON.stringify(result, null, 2))
