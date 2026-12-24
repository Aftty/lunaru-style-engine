// Exercise the studio's inline scoring and search without a browser, images or weights.
import assert from "node:assert/strict"
import { readFile } from "node:fs/promises"
import test from "node:test"
import { runInNewContext } from "node:vm"

const code = await readFile(new URL("../lse/studio/safe.js", import.meta.url), "utf8")
function studio(classes) {
  const nodes = new Map()
  function el(_, textContent) {
    return {
      textContent,
      value: "",
      children: [],
      replaceChildren(...items) {
        this.children = items
      },
      append(child) {
        this.children.push(child)
      },
      setAttribute() {},
    }
  }
  const $ = (id) => {
    if (!nodes.has(id)) nodes.set(id, el())
    return nodes.get(id)
  }
  const safe = {
    source: "https://danbooru.donmai.us/tags",
    tags: { first: 1, second: 2, third: 3 },
    aliases: { old_name: "first", old_name2: "first", old_name_3: "third" },
    exact: { posts: [] },
    classes,
  }
  const current = { result: {} }
  const app = { $, el, safe, current, URL, showTab() {} }
  runInNewContext(code, app)
  return {
    $,
    rank(weights, limit = 5, min = 0) {
      $("topk").value = limit
      $("cutoff").value = min
      current.logits = Float64Array.from(weights, (v) => Math.log(v) + 1000)
      app.applyScores()
      return structuredClone(current.result)
    },
  }
}

test("sum aliases before threshold and top-k, primary ID from the strongest class", () => {
  const ui = studio(["first", "second", "first", null])
  const r = ui.rank([2, 4, 3, 1], 1, 0.45)
  assert.equal(r.status, "ranked")
  assert.equal(r.score_type, "artist_softmax_not_authorship_probability")
  assert.equal(r.views, 2)
  assert.equal(r.candidates.length, 1)
  const [top] = r.candidates
  assert.equal(top.tag, "first")
  assert.equal(top.tag_id, 1)
  assert.equal(top.rank, 1)
  assert.equal(top.class_id, 2)
  assert.deepEqual(top.class_ids, [0, 2])
  assert.ok(Math.abs(top.score - 0.5) < 1e-12)
  assert.equal(ui.rank([2, 4, 3, 1], 1, 0.55).reason, "no_clear_match")
})

test("unresolved classes never combine, are never promoted and retain their ranks", () => {
  const ui = studio([null, "first", "second", null])
  const r = ui.rank([3, 4, 1, 2])
  assert.deepEqual(
    r.candidates.map((t) => t.rank),
    [1, 4],
  )
  assert.ok(!("class_ids" in r.candidates[0]))
  assert.ok(Math.abs(r.candidates[0].score - 0.4) < 1e-12)
  const held = ui.rank([5, 4, 1, 2])
  assert.equal(held.reason, "unverified_top_tag")
  assert.deepEqual(held.candidates, [])
})

test("near tie across artists holds while ties inside one artist keep the first ID", () => {
  const ui = studio(["first", "second", "first"])
  assert.equal(ui.rank([1, 2.0000001, 1]).reason, "no_clear_match")
  assert.equal(ui.rank([1, 1, 1]).candidates[0].class_id, 0)
})

test("an alias search links each canonical name only once with the general rating filter", () => {
  const { $ } = studio(["first", "third"])
  $("tagQuery").value = "Old Name"
  $("tagQuery").oninput()
  const links = $("tagList").children.map((row) => row.children[0])
  assert.deepEqual(
    links.map((link) => link.textContent),
    ["first", "third"],
  )
  assert.equal(links[0].href, "https://danbooru.donmai.us/posts?tags=first+rating%3Ag")
})
