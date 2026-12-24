// Exercise the actual Lunaru shell offline on a throwaway copy, never on a live site.
import assert from "node:assert/strict"
import { execFileSync } from "node:child_process"
import { cp, mkdir, mkdtemp, writeFile } from "node:fs/promises"
import { createRequire } from "node:module"
import { join, resolve, sep } from "node:path"
import { validateDraft } from "./bridge.mjs"
const { chromium } = createRequire(new URL("../web/package.json", import.meta.url))("playwright-core")

const [checkout, real] = process.argv.slice(2)
const draft = {
  format: "nai",
  artists: [{ name: "example_artist", weight: 1.2 }],
  subject: "cloud",
  background: "sky",
  light: "",
  composition: "",
  quality: "",
  negative: { pixai: "", nai: "test" },
}
assert.throws(() => validateDraft({ ...draft, artists: [{ name: "bad", weight: Infinity }] }))
assert.throws(() => validateDraft({ ...draft, format: "unknown" }))
const mock = `<!doctype html><script>
addEventListener('message',e=>{
  if(e.origin===location.origin && e.source===parent && e.data.type==='lse:image' && e.data.file instanceof File)
    document.body.textContent=e.data.file.type
})
parent.postMessage({type:"lse:ready"}, location.origin)
</script><button onclick='parent.postMessage({type:"lse:prompt",draft:${JSON.stringify(draft)}},location.origin)'>Apply</button>`
await mkdir("runs/v3", { recursive: true })
const root = await mkdtemp(resolve("runs/v3/lunaru-"))
const files = join(root, "public")
await cp(join(checkout, "public"), files, { recursive: true })
const html = real || join(root, "test.html")
if (!real) await writeFile(html, mock)
execFileSync("python", ["scripts/install_lunaru.py", root, html])
const browser = await chromium.launch({ executablePath: process.env.CHROMIUM || "/usr/bin/chromium" })
try {
  for (const width of [390, 1200]) {
    const page = await browser.newPage({ viewport: { width, height: 850 }, serviceWorkers: "block" })
    const errors = []
    page.on("pageerror", (e) => errors.push(e.message))
    page.setDefaultTimeout(12000)
    await page.route("**/*", async (route) => {
      const url = new URL(route.request().url())
      if (url.origin !== "http://localhost") return route.abort()
      if (url.pathname === "/") return route.fulfill({ path: join(checkout, "gallery.html") })
      const path = resolve(files, "." + url.pathname)
      if (!path.startsWith(files + sep)) return route.abort()
      return route.fulfill({ path })
    })
    await page.goto("http://localhost/")
    await page.locator('[data-act="analysis"]:visible').first().click()
    await page.click('[data-act="lseV3"]')
    const frame = page.frameLocator("#analysis iframe")
    await page.locator("#analysis iframe").waitFor()
    await page.locator("#analysis [role=status]").waitFor({ state: "hidden" })
    assert.ok(
      await page.evaluate(
        () =>
          document.querySelector("#analysis").scrollWidth <= document.querySelector("#analysis").clientWidth,
      ),
    )
    if (!real) {
      // A window other than this modal's iframe cannot inject a draft.
      await page.evaluate(
        (draft) => window.postMessage({ type: "lse:prompt", draft }, location.origin),
        draft,
      )
      await Promise.all([
        page.waitForEvent("dialog").then((d) => d.dismiss()),
        frame.locator("button").click(),
      ])
      assert.equal(await page.locator("#studio").count(), 0)
      await Promise.all([
        page.waitForEvent("dialog").then((d) => d.accept()),
        frame.locator("button").click(),
      ])
      assert.equal(await page.inputValue("#studioOutput"), "1.2::example artist::, cloud, sky")
    }
    await page.click('#modal [data-act="close"]')
    await page.waitForFunction(() => !history.state?.analysis)
    // Trigger Lunaru's built-in offline gallery without issuing any external HTTP request.
    await page.evaluate(() => {
      const b = document.createElement("button")
      b.dataset.act = "local"
      document.body.append(b)
      b.click()
      b.remove()
    })
    await page.locator("[data-open]").first().click()
    await page.waitForFunction(() => document.querySelector("#big").naturalWidth > 0)
    await page.click('[data-act="lseV3Art"]')
    if (real) {
      await frame.locator("#name").filter({ hasText: "lunaru.webp" }).waitFor()
      await frame.locator('[data-tab="draft"]').click()
      await frame.locator("#manualTag").fill("kasuga_(kasuga39)")
      await frame.locator("#addArtist").click()
      await frame.locator("#extraTerms").fill("stars")
      await frame.locator("#negative").fill("test negative")
      const format = width === 390 ? "nai" : "pixai"
      await frame.locator("#vFormat").selectOption(format)
      const expected = await frame.locator("#positive").inputValue()
      await Promise.all([
        page.waitForEvent("dialog").then((d) => d.accept()),
        frame.locator("#sendDraft").click(),
      ])
      assert.equal(await page.inputValue("#studioOutput"), expected)
      assert.equal(await page.inputValue('[data-field="negative"]'), "test negative")
      const memory = await page.evaluate(() => JSON.parse(localStorage.getItem("lunaru:drafts2")))
      assert.equal(memory[format].artists[0].name, "kasuga_(kasuga39)")
    } else await frame.getByText("image/webp").waitFor()
    assert.deepEqual(errors, [])
    await page.close()
    console.log(
      width,
      real ? "installed Studio + current artwork" : "mock bridge + draft + current artwork",
      "OK",
    )
  }
} finally {
  await browser.close()
}
