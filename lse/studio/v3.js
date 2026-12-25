// Vision runs independently of the optional illustration classifier.
;(() => {
  const net = safe.vision
  const solo = safe.standalone === true
  const brand = safe.v5 ? "Vision 5" : solo ? "Vision 4" : "Vision 3"
  const controls = net.controls ? new Float32Array(decodeBinary(net.controls.vectors).buffer) : null
  function negativeMatch(z) {
    let best = -2
    if (controls) {
      if (controls.length !== net.controls.count * z.length) throw Error("invalid negative references")
      for (let i = 0; i < controls.length; i += z.length)
        best = Math.max(best, dot(z, controls.subarray(i, i + z.length)))
    }
    return best
  }
  const pairStatus = el("p", "", "sub")
  $("changes").before(pairStatus)
  const nav = document.querySelector(".right nav")
  const promptTab = el("button", "프롬프트")
  promptTab.dataset.tab = "draft"
  promptTab.onclick = () => showTab("draft")
  nav.append(promptTab)
  const block = (id, html, kind = "section") => {
    const node = el(kind, undefined, "visionBlock")
    node.id = id
    node.innerHTML = html
    return node
  }
  if (!safe.v5) {
    $("ranking").prepend(
      block(
        "visionBox",
        `
    <div class="row"><h2>Lunaru Vision <em>3</em></h2><small id="visionStatus">기기 내 실행</small></div>
    <p id="visionInfo"></p><div id="visionCandidates"></div>
    <details id="visionRelated" hidden><summary>비슷한 소장품</summary><div id="visionWorks"></div></details>
  `,
      ),
    )
    $("visionInfo").textContent =
      "이미지를 열면 내장 모델이 미술관 작가 " +
      net.labels.length +
      "명의 작품과 비교합니다. 일러스트 작가 후보는 아래에서 별도 모델을 선택하세요."
    if (!solo) $("ranking").querySelector("#visionBox + .row h2").textContent = "Danbooru 작가 후보"
  }
  $("basis").after(block("views", ""))
  $("views").hidden = true
  $("profile").append(
    block(
      "tiles",
      `<h2>영역별 특징</h2>
    <p>같은 크기로 축소한 그림에서 밝기와 선의 밀도를 비교합니다.</p><div id="localMaps"></div>
    <details><summary>세부 영역 선택</summary><p>작품에서 살펴볼 위치를 고르세요. 선택한 칸의 측정값은 전체와 다를 수 있습니다.</p>
    <div id="zonePicker"></div><div id="zoneInfo" aria-live="polite"></div></details>`,
    ),
  )
  const pane = block(
    "draft",
    `
    <div class="row"><h2>프롬프트 편집</h2><select id="vFormat" aria-label="플랫폼"><option value="pixai">PixAI</option><option value="nai">NovelAI</option></select></div>
    <h3>그림체 태그</h3><p>색과 선을 측정한 추천어입니다. 누르면 적용을 바꿉니다.</p>
    <div id="descriptors"></div>
    <h3>작태 조합</h3><p>원하는 후보만 선택하세요. 가중치는 직접 조절하며 실제 혼합 비율을 뜻하지 않습니다.</p>
    <div id="pickArtists"></div><div class="inputRow"><input id="manualTag" placeholder="공식 작가 태그 또는 별칭" maxlength="255" aria-label="작가 태그 추가"><button id="addArtist">추가</button></div>
    <div id="mix"></div>
    <label>추가 태그<input id="extraTerms" maxlength="600" placeholder="예시　night sky, stars"></label>
    <label>생성 결과<textarea readonly id="positive" rows="3"></textarea></label>
    <label>네거티브<input id="negative" maxlength="600" placeholder="제외할 표현"></label>
    <div class="buttonWrap"><button id="copyDraft">긍정 복사</button><button id="copyNeg">네거티브 복사</button><button id="sendDraft" hidden>Lunaru로 보내기</button></div>
    <h3>이 기기에 저장</h3><p>이미지를 제외한 태그, 작태 조합과 특징을 최대 30건 저장합니다.</p>
    <div class="buttonWrap"><button id="pinResult">현재 조합 저장</button><button id="clearShelf">기록 삭제</button></div>
    <div id="shelf"></div>`,
    "article",
  )
  pane.hidden = true
  nav.parentElement.append(pane)
  const userTerms = {
    monochrome: "흑백",
    vibrant_colors: "선명한 색",
    muted_colors: "차분한 색",
    high_key: "밝은 톤",
    low_key: "어두운 톤",
    high_contrast: "강한 대비",
    flat_color: "평면 채색",
    lineart: "선화",
    warm_colors: "따뜻한 색",
    cool_colors: "차가운 색",
  }
  function descriptors(v) {
    if (v.low_information) return []
    const flags = [
      v.saturation < 0.055,
      v.saturation > 0.52,
      v.saturation >= 0.055 && v.saturation < 0.22,
      v.luma > 0.7,
      v.luma < 0.3,
      v.contrast >= 0.24,
      v.flat_area > 0.62,
      v.dark_ridges > 0.1,
      v.warmth > 0.09,
      v.warmth < -0.09,
    ]
    return Object.keys(userTerms).filter((_, i) => flags[i])
  }
  function sampleGrid({ data, width, height }) {
    const out = new Uint8ClampedArray(64 * 64 * 4)
    for (let y = 0; y < 64; y++)
      for (let x = 0; x < 64; x++) {
        const i = 4 * (64 * y + x)
        let r = 8,
          g = 8,
          b = 8
        for (let v = 0; v < 4; v++)
          for (let u = 0; u < 4; u++) {
            const offset =
              4 *
              (Math.floor(((8 * y + 2 * v + 1) * height) / 512) * width +
                Math.floor(((8 * x + 2 * u + 1) * width) / 512))
            r += data[offset]
            g += data[offset + 1]
            b += data[offset + 2]
          }
        out.set([r >> 4, g >> 4, b >> 4, 255], i)
      }
    return out
  }
  function regionStats(data, x, y, w, h) {
    const area = new Uint8ClampedArray(w * h * 4)
    for (let r = 0; r < h; r++) {
      const k = 4 * ((r + y) * 64 + x)
      area.set(data.subarray(k, k + w * 4), r * w * 4)
    }
    const { luma, saturation, edge_density, contrast, flat_area, dark_ridges } = extract({
      width: w,
      height: h,
      data: area,
    }).visual
    return { luma, saturation, edge_density, contrast, flat_area, dark_ridges }
  }
  let ready
  async function init() {
    const url = (bytes, type) => URL.createObjectURL(new Blob([bytes], { type }))
    const mod = url(decodeBinary(safe.runtime), "text/javascript")
    let wasm
    try {
      const payload = new Blob([decodeBinary(safe.wasm)])
      const stream = safe.compressed
        ? payload.stream().pipeThrough(new DecompressionStream("gzip"))
        : payload.stream()
      wasm = url(await new Response(stream).blob(), "application/wasm")
    } catch (error) {
      URL.revokeObjectURL(mod)
      throw error
    }
    try {
      const bytes = decodeBinary(net.onnx)
      const hash = await crypto.subtle.digest("SHA-256", bytes)
      if (Array.from(new Uint8Array(hash), (v) => v.toString(16).padStart(2, "0")).join("") !== net.sha256)
        throw Error("Vision checksum error")
      const ort = await import(mod)
      ort.env.wasm.numThreads = 1
      ort.env.wasm.wasmPaths = { wasm }
      const session = await ort.InferenceSession.create(bytes, { executionProviders: ["wasm"] })
      return { session, ort }
    } finally {
      URL.revokeObjectURL(mod)
      URL.revokeObjectURL(wasm)
    }
  }
  async function outputs(pixels, hist) {
    const { session, ort } = await (ready ??= init())
    const rgb = new Float32Array(64 * 64 * 3)
    for (let i = 0; i < 4096; i++) rgb.set(pixels.subarray(i * 4, i * 4 + 3), 3 * i)
    return session.run({
      rgb: new ort.Tensor("float32", rgb, [1, 64, 64, 3]),
      histogram: new ort.Tensor("float32", Float32Array.from(hist), [1, 300]),
    })
  }
  async function compareTo(data, small, hist) {
    const base = current
    base.pair = data
    pairStatus.textContent = "학습한 그림체 특징을 비교하고 있습니다."
    try {
      if (!small || base.result.visual.low_information) throw Error()
      await base.pending
      if (!base.embedding || current !== base || data !== base.pair) throw Error()
      const out = await outputs(small, hist)
      if (current !== base || data !== base.pair) return
      const similarity = Math.min(1, Math.max(-1, dot(base.embedding, out.embedding.data)))
      if (!Number.isFinite(similarity)) throw Error()
      base.result.comparison.vision_cosine = similarity
      pairStatus.textContent = brand + " 학습 특징 유사도　" + similarity.toFixed(3)
    } catch {
      if (base === current && data === base.pair) pairStatus.textContent = brand + " 비교 보류"
    }
  }
  async function infer(data, pixels, hist, id) {
    try {
      const out = await outputs(pixels, hist)
      if (data !== current) return
      const s = out.scores.data,
        d = out.similarities.data
      if (!s.every(Number.isFinite) || !d.every(Number.isFinite)) throw Error("invalid scores")
      if (solo) {
        if (!out.embedding.data.every(Number.isFinite)) throw Error("invalid embedding")
        data.embedding = Array.from(out.embedding.data)
        const result = classifyV4(s, d, id)
        data.result.vision = result
        data.digest = id
        data.result.status = result.status
        data.result.candidates = result.candidates
        paintVision(result)
        historyList()
        globalThis.v3Refresh(data.result)
        return
      }
      const rank = (v) => Array.from(v.keys()).sort((a, b) => v[b] - v[a])
      const order = rank(s),
        nearest = rank(d),
        top = s[order[0]],
        second = s[order[1]]
      const metric = top - 0.5 * second + d[nearest[0]]
      const votes = nearest.slice(0, 5).map((i) => net.works[i].artist)
      const winner = net.labels[order[0]]
      const negative = negativeMatch(out.embedding.data)
      const accept =
        d[nearest[0]] > negative + 1e-6 &&
        top > 0 &&
        top - second > 1e-7 &&
        metric >= net.threshold &&
        votes[0] === winner &&
        votes.filter((x) => x === winner).length > votes.length / 2
      const candidates = accept ? order.slice(0, 5).map((i) => ({ artist: net.labels[i], score: s[i] })) : []
      const related = nearest
        .filter((i) => net.works[i].id !== id)
        .slice(0, 5)
        .map((i) => ({ ...net.works[i], similarity: d[i] }))
      data.result.vision = {
        model: "LSE Vision 3",
        status: accept ? "ranked" : "unknown",
        confidence_metric: metric,
        ...(controls ? { nearest_control: negative } : {}),
        threshold: net.threshold,
        score_type: "ranking_only",
        candidates,
        related,
      }
      data.embedding = Array.from(out.embedding.data)
      paintVision(data.result.vision)
      historyList()
    } catch (e) {
      ready = null
      if (data !== current) return
      if (solo) data.result.status = "unavailable"
      data.result.vision = { status: "unavailable" }
      paintVision(data.result.vision)
    } finally {
      if (data === current) $("save").disabled = data.result.status === "running"
    }
  }
  function paintVision(r) {
    if (solo) return paintV4(r)
    $("visionStatus").textContent =
      { ranked: "참고 후보", unknown: "판단 보류", unavailable: "실행 불가", low_information: "정보 부족" }[
        r.status
      ] || "분석 중"
    $("visionInfo").textContent =
      {
        ranked:
          "미술관 작가 " +
          net.labels.length +
          "명 안에서 비교한 순위입니다. 작품 소재와 인쇄 방식에 영향을 받습니다.",
        unknown: "참조 작가와 차이가 있어 후보를 보류했습니다. 유사 작품은 따로 볼 수 있습니다.",
        unavailable:
          "내장 모델을 시작하지 못했습니다. WASM, gzip, 해시 검증을 지원하는 최신 브라우저로 열어주세요.",
        low_information: "색의 변화가 적어 모델을 실행하지 않았습니다.",
      }[r.status] || "미술관 소장품과 그림체를 비교하고 있습니다."
    $("visionCandidates").replaceChildren()
    for (const item of r.candidates || []) row($("visionCandidates"), item.artist, item.score.toFixed(3))
    $("visionRelated").hidden = !r.related?.length
    $("visionWorks").replaceChildren()
    for (const work of r.related || []) {
      const a = el("a", work.artist + " · " + (work.title || work.accession || work.id.slice(0, 8)))
      if (/^\d+\.\d+$/.test(work.accession)) {
        a.href = "https://www.clevelandart.org/art/" + work.accession
        a.rel = "noopener noreferrer"
        a.target = "_blank"
      }
      $("visionWorks").append(a)
    }
  }
  function button(text, fn) {
    const b = el("button", text)
    b.onclick = fn
    return b
  }
  const picked = new Map()
  let active = new Set(),
    owner
  const namesFor = (k) => k.replaceAll("_", " ")
  function compose() {
    if (!current) return
    const format = $("vFormat").value
    const artists = [...picked].map(([name, weight]) => ({ name, weight }))
    const tags = [
      ...new Set(
        [...active].map(namesFor).concat(
          $("extraTerms")
            .value.split(",")
            .map((s) => s.trim())
            .filter(Boolean),
        ),
      ),
    ]
    const negative = { pixai: "", nai: "" }
    negative[format] = $("negative").value
    const draft = {
      format,
      artists,
      subject: tags.join(", "),
      light: "",
      background: "",
      composition: "",
      quality: "",
      negative,
    }
    const phrases = artists.map(({ name, weight: w }) => {
      const t = namesFor(name)
      if (format === "nai") return w === 1 ? t : w.toFixed(1) + "::" + t + "::"
      const token = "artist:" + t.replace(/[()]/g, "\\$&")
      return w === 1 ? token : "(" + token + ":" + w.toFixed(1) + ")"
    })
    $("positive").value = [...phrases, ...tags].join(", ")
    current.result.prompt = { draft, positive: $("positive").value }
    return draft
  }
  function renderTerms() {
    $("descriptors").replaceChildren()
    for (const term of new Set([...current.result.tags, ...active])) {
      const b = button(userTerms[term], () => {
        if (active.has(term)) active.delete(term)
        else active.add(term)
        renderTerms()
      })
      b.setAttribute("aria-pressed", active.has(term))
      $("descriptors").append(b)
    }
    if (!$("descriptors").children.length) $("descriptors").textContent = "추천할 특징이 뚜렷하지 않습니다."
    compose()
  }
  function add(name) {
    if (!tagIndex.has(name) || /[,{}[\]\\]/.test(name)) return notify("작가 태그를 확인하세요.")
    if (picked.size >= 6) return notify("최대 6명까지 선택할 수 있습니다.")
    if (!picked.has(name)) picked.set(name, 1)
    renderMix()
  }
  function renderMix() {
    $("mix").replaceChildren()
    for (const [name, value] of picked) {
      const line = el("div", undefined, "mixRow"),
        input = el("input"),
        weight = el("span", value.toFixed(1))
      Object.assign(input, { type: "range", min: 0.1, max: 3, step: 0.1, value })
      input.setAttribute("aria-label", name + " 가중치")
      input.oninput = () => {
        picked.set(name, +input.value)
        weight.textContent = (+input.value).toFixed(1)
        compose()
      }
      line.append(
        el("span", name),
        input,
        weight,
        button("삭제", () => {
          picked.delete(name)
          renderMix()
        }),
      )
      $("mix").append(line)
    }
    compose()
  }
  $("addArtist").onclick = () => {
    const n = $("manualTag").value.trim().toLowerCase().replace(/\s+/g, "_")
    add(tagAliases.get(n) ?? n)
    $("manualTag").value = ""
  }
  for (const k of ["vFormat", "negative", "extraTerms"]) $(k).oninput = compose
  $("copyDraft").onclick = () => copy($("positive").value)
  $("copyNeg").onclick = () => copy($("negative").value)
  const key = safe.v5 ? "lunaru.vision.5.saved" : solo ? "lunaru.vision.4.saved" : "lunaru.vision.3.saved"
  function readShelf() {
    try {
      const a = JSON.parse(localStorage.getItem(key) || "[]")
      return Array.isArray(a)
        ? a
            .filter(
              (i) =>
                i.model === net.sha256 &&
                Array.isArray(i.vec) &&
                i.vec.length === (net.dimensions ?? 396) &&
                i.vec.every(Number.isFinite) &&
                typeof i.name === "string" &&
                Array.isArray(i.artists) &&
                Array.isArray(i.tags),
            )
            .slice(0, 30)
        : []
    } catch {
      return []
    }
  }
  function historyList() {
    $("shelf").replaceChildren()
    $("pinResult").disabled = !current?.embedding
    if (!current?.embedding) return
    const entries = readShelf()
      .map((n) => ({ ...n, score: dot(n.vec, current.embedding) }))
      .sort((a, b) => b.score - a.score)
    for (const item of entries) {
      const b = button(item.name + " · 유사도 " + item.score.toFixed(3), () => {
        picked.clear()
        for (const a of item.artists.slice(0, 6))
          if (a && tagIndex.has(a.name) && a.weight >= 0.1 && a.weight <= 3) picked.set(a.name, +a.weight)
        active = new Set(item.tags.filter((k) => Object.hasOwn(userTerms, k)))
        $("extraTerms").value = String(item.extra).slice(0, 600)
        $("negative").value = String(item.negative).slice(0, 600)
        $("vFormat").value = item.format === "nai" ? "nai" : "pixai"
        renderTerms()
        renderMix()
        notify("저장한 조합을 불러왔습니다.")
      })
      $("shelf").append(b)
    }
  }
  $("pinResult").onclick = () => {
    if (!current?.embedding) return
    const draft = compose()
    const item = {
      model: net.sha256,
      name: current.name,
      vec: current.embedding,
      tags: [...active],
      extra: $("extraTerms").value,
      negative: $("negative").value,
      format: draft.format,
      artists: draft.artists,
    }
    try {
      localStorage.setItem(key, JSON.stringify([item, ...readShelf()].slice(0, 30)))
      historyList()
      notify("이 기기에 저장했습니다.")
    } catch {
      notify("브라우저 저장 공간을 확인하세요.")
    }
  }
  $("clearShelf").onclick = () => {
    if (!confirm("저장한 조합과 특징 기록을 모두 삭제할까요?")) return
    try {
      localStorage.removeItem(key)
      historyList()
    } catch {
      notify("저장소 접근이 차단되었습니다.")
    }
  }
  const cells = [
    "왼쪽 상단",
    "상단 중앙",
    "오른쪽 상단",
    "왼쪽 중단",
    "중앙",
    "오른쪽 중단",
    "왼쪽 하단",
    "하단 중앙",
    "오른쪽 하단",
  ]
  function picker() {
    const picker = $("zonePicker")
    picker.replaceChildren()
    $("zoneInfo").replaceChildren()
    picker.parentElement.hidden = !current.small
    if (!current.small) return
    picker.style.backgroundImage = 'url("' + current.image + '")'
    for (const [i, name] of cells.entries()) {
      const b = button(String(i + 1), () => {
        for (const other of picker.children) other.setAttribute("aria-pressed", other === b)
        const j = i % 3,
          k = Math.floor(i / 3)
        const v = regionStats(current.small, 21 * j, 21 * k, j === 2 ? 22 : 21, k === 2 ? 22 : 21)
        current.result.selected_region = { row: k + 1, column: j + 1, ...v }
        $("zoneInfo").replaceChildren(el("h3", name))
        for (const [field, label] of Object.entries({
          luma: "밝기",
          saturation: "채도",
          edge_density: "윤곽",
          contrast: "대비",
          flat_area: "평면",
          dark_ridges: "어두운 선",
        }))
          row($("zoneInfo"), label, pct(v[field]))
      })
      b.setAttribute("aria-label", name)
      b.setAttribute("aria-pressed", "false")
      picker.append(b)
    }
  }
  globalThis.v3Prepare = (data, pixels, raw, id, pair) => {
    if (pair && safe.v5) return
    if (pair) return compareTo(data, data.result.visual.low_information ? null : sampleGrid(pixels), raw)
    const result = data.result
    result.tags = descriptors(result.visual)
    if (result.visual.low_information) {
      result.regions = {}
      result.vision = { status: "low_information" }
      return
    }
    const small = sampleGrid(pixels)
    result.regions = Object.fromEntries(
      Object.entries({
        top: [0, 0, 64, 24],
        middle: [0, 20, 64, 24],
        bottom: [0, 40, 64, 24],
        center: [16, 16, 32, 32],
      }).map(([n, args]) => [n, regionStats(small, ...args)]),
    )
    data.small = small
    if (safe.v5) {
      // Reuse the measured colour and edge descriptor. No second inference session.
      data.digest = id
      data.embedding = data.vector
      result.vision = { status: "measured", descriptor: "visual-300" }
      return
    }
    result.vision = { status: "running" }
    data.pending = infer(data, small, raw, id)
  }
  globalThis.v3Refresh = (r) => {
    if (!current || !r.vision) return
    if (owner !== current) {
      owner = current
      picker()
      active = new Set(r.tags)
      picked.clear()
      for (const k of ["negative", "extraTerms", "manualTag"]) $(k).value = ""
      if (safe.v5) {
        $("enrolConsent").checked = false
        $("enrolStatus").textContent = ""
        renderProfiles()
      } else paintVision(r.vision)
      renderTerms()
      renderMix()
      historyList()
      $("localMaps").replaceChildren()
      const names = { top: "상단", middle: "중단", bottom: "하단", center: "중심" }
      for (const [k, v] of Object.entries(r.regions)) {
        const line = el("div", undefined, "zone")
        line.append(el("strong", names[k]))
        for (const [title, field] of [
          ["밝기", "luma"],
          ["채도", "saturation"],
          ["윤곽", "edge_density"],
        ]) {
          const box = el("div", title + " " + pct(v[field])),
            bar = el("i")
          bar.style.width = pct(v[field])
          box.append(bar)
          line.append(box)
        }
        $("localMaps").append(line)
      }
    }
    if (r.vision.status === "running")
      queueMicrotask(() => {
        $("save").disabled = true
      })
    const views = r.view_candidates
    $("views").hidden = !views
    $("views").replaceChildren()
    if (views) {
      $("views").append(el("h3", "영역별 작태 비교"))
      for (const [k, text] of [
        ["center", "중앙"],
        ["full", "전체"],
      ])
        row($("views"), text, views[k]?.tag || "판단 보류")
      $("views").append(el("p", "영역별 1순위입니다. 서로 달라도 혼합 제작 여부는 알 수 없습니다."))
    }
    const options = new Set(r.candidates.map((x) => x.tag))
    for (const v of Object.values(views || {})) if (v?.tag) options.add(v.tag)
    $("pickArtists").replaceChildren(...[...options].map((tag) => button("+ " + tag, () => add(tag))))
  }
  if (solo) configureV4()
  document.querySelector(".brand small").textContent = safe.v5 ? "5.0" : solo ? "4.0" : "3.0"
  $("about").textContent = "Lunaru " + brand + " · " + safe.checked_utc
  if (parent !== window && /^https?:$/.test(location.protocol)) {
    $("sendDraft").hidden = false
    $("sendDraft").onclick = () =>
      parent.postMessage({ type: "lse:prompt", draft: compose() }, location.origin)
    window.addEventListener("message", (e) => {
      if (
        e.origin === location.origin &&
        e.source === parent &&
        e.data?.type === "lse:image" &&
        e.data.file instanceof File
      )
        openPicture(e.data.file)
    })
    parent.postMessage({ type: "lse:ready" }, location.origin)
  }
})()
