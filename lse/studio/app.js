const $ = (id) => document.getElementById(id)
const { model, pictures, samples, cma, safe } = JSON.parse($("payload").textContent)
if (safe?.v5) $("payload").remove()
const names = {
  "Katsukawa Shunshō": "가쓰카와 슌쇼",
  "Katsushika Hokusai": "가쓰시카 호쿠사이",
  "Kitagawa Utamaro": "기타가와 우타마로",
  "Suzuki Harunobu": "스즈키 하루노부",
  "Torii Kiyonaga": "도리이 기요나가",
  "Utagawa Hiroshige": "우타가와 히로시게",
}
const labels = {
  warm: "따뜻한 색감",
  cool: "차가운 색감",
  neutral: "중성 색감",
  light: "밝은 톤",
  dark: "어두운 톤",
  mid: "중간 톤",
  muted: "차분한 채색",
  vivid: "선명한 채색",
  moderate: "적당한 채도",
  soft: "부드러운 대비",
  crisp: "뚜렷한 대비",
  even: "고른 밝기",
  left: "왼쪽이 밝음",
  right: "오른쪽이 밝음",
  top: "위쪽이 밝음",
  bottom: "아래쪽이 밝음",
}
const measures = {
  saturation: "채도",
  value: "명도",
  contrast: "대비",
  edge_density: "윤곽 밀도",
  dark_ridges: "가는 선",
  flat_area: "평탄 영역",
}
const pct = (value) => Math.round(value * 100) + "%"
const artist = (label) => names[label] || label
const el = (tag, text, cl) => {
  const a = document.createElement(tag)
  if (text !== undefined) a.textContent = text
  if (cl) a.className = cl
  return a
}
function row(parent, name, value) {
  const line = el("div", undefined, "row")
  line.append(el("span", name), el("span", value, "score"))
  parent.append(line)
}
let pairUrl
let current = null,
  tab = "profile",
  list = "works",
  timer,
  revision = 0
const domain = model?.domain === "synthetic" ? "합성 패턴" : cma ? "역사 목판화" : "등록 작품"
$("about").textContent =
  "Lunaru Style Engine 3.0 · 개발판" + (cma ? "　/　The Cleveland Museum of Art · CC0" : "")
if (!safe)
  $("warning").textContent =
    domain +
    " " +
    model.labels.length +
    "개 라벨과 비교한 실험 결과입니다. 후보 점수는 순위를 정하는 값이며 저작자 확인에 사용할 수 없습니다."
function notify(text) {
  clearTimeout(timer)
  $("toast").textContent = text
  $("toast").hidden = false
  timer = setTimeout(() => ($("toast").hidden = true), 2200)
}
async function copy(text) {
  try {
    await navigator.clipboard.writeText(text)
    notify("복사했습니다.")
  } catch {
    window.prompt("아래 내용을 복사하세요.", text)
  }
}
function showTab(id) {
  tab = id
  if (safe) $("intro").hidden = !!current || id === "ranking"
  for (const b of document.querySelectorAll("[data-tab]")) {
    b.setAttribute("aria-pressed", b.dataset.tab === id)
    $(b.dataset.tab).hidden = (!current && !(safe && id === "ranking")) || b.dataset.tab !== id
  }
}
function showProfile(v) {
  $("swatches").replaceChildren(
    ...v.palette.map(({ hex, share }) => {
      const btn = el("button")
      btn.title = hex + " · " + pct(share) + " · 복사"
      const swatch = el("i")
      swatch.style.background = hex
      btn.append(swatch, hex.toUpperCase())
      btn.onclick = () => copy(hex)
      return btn
    }),
  )
  $("temp").textContent = labels[v.temperature]
  $("measures").replaceChildren(
    ...Object.entries(measures).map(([key, name]) => {
      const d = el("div", name, "meter"),
        track = el("span"),
        fill = el("i")
      fill.style.width = pct(v[key])
      track.append(fill)
      d.append(track, el("b", pct(v[key])))
      d.title =
        {
          contrast: "밝기 표준편차",
          edge_density: "주변 밝기가 급격히 변하는 픽셀 비율",
          dark_ridges: "양옆보다 어두운 가는 윤곽의 비율",
          flat_area: "주변 밝기가 일정한 픽셀 비율",
        }[key] || name
      return d
    }),
  )
  $("chart").replaceChildren(
    ...v.histogram.map((n, i) => {
      const bar = el("span")
      bar.style.height = pct(n / Math.max(...v.histogram))
      bar.style.background = "hsl(53,7%," + (23 + i * 3.9) + "%)"
      bar.title = "밝기 " + 16 * i + "–" + (16 * i + 15) + " · " + pct(n)
      return bar
    }),
  )
  $("direction").textContent = labels[v.light_balance]
  $("dark").textContent = "어두운 영역 " + pct(v.shadows)
  $("light").textContent = "밝은 영역 " + pct(v.highlights)
  $("hints").replaceChildren(...v.mood_hints.map((label) => el("span", labels[label])))
}
function showRanks(r) {
  if (safe) return safeRanks(r)
  $("status").textContent = r.reason ? "판단 보류" : "후보 순위"
  $("reason").textContent =
    {
      low_information: "색 변화가 적거나 크기가 너무 작아 후보를 표시하지 않습니다.",
      ambiguous: "상위 후보를 구분하기 어렵습니다.",
      below_threshold:
        "검증 기준에 미달해 후보를 보류했습니다. 아래에서 시각적으로 가까운 작품과 작가를 찾을 수 있습니다.",
    }[r.reason] || "등록된 라벨 중 분류 점수가 높은 순서입니다."
  $("basis").textContent =
    r.evidence === null
      ? ""
      : "판정 지표 " + r.evidence.toFixed(3) + "　/　수락 기준 " + r.threshold.toFixed(3)
  $("candidates").replaceChildren()
  r.candidates.forEach((entry, i) =>
    row($("candidates"), i + 1 + "　" + artist(entry.label), entry.score.toFixed(3)),
  )
}
function related(id) {
  list = id
  if (!current || safe) return
  document.querySelector(".related").hidden = false
  for (const b of document.querySelectorAll("[data-list]"))
    b.setAttribute("aria-pressed", b.dataset.list === id)
  const grid = $("matches"),
    works = id === "works"
  grid.className = id
  grid.replaceChildren()
  $("info").textContent = works
    ? "참고작 " + model.works.length + "점 · 코사인 순"
    : "작가별 평균 특징 · 코사인 순"
  if (current.result.visual.low_information) {
    grid.append(el("p", "특징이 부족합니다."))
    return
  }
  if (!works) {
    for (const a of current.result.similar_artists) {
      const d = el("div", undefined, "artist")
      row(d, artist(a.label), a.cosine.toFixed(3))
      d.append(el("small", "참고작 " + model.works.filter((w) => w.label === a.label).length + "점"))
      grid.append(d)
    }
    return
  }
  for (const w of current.result.similar_works) {
    const src = pictures[w.id],
      tile = el(src ? "button" : "div")
    const name = artist(w.label) + " · " + (w.accession || w.id.slice(0, 8))
    if (src) {
      const im = el("img")
      im.src = src
      im.alt = name
      tile.append(im)
      tile.title = name + " 비교"
      tile.onclick = () => {
        const v = model.vectors[model.works.findIndex((x) => x.id === w.id)]
        openPicture({ image: src, name: name + " (미리보기)", vector: v }, true)
      }
    }
    row(tile, artist(w.label), w.cosine.toFixed(3))
    if (!src) tile.append(el("small", w.accession || w.id.slice(0, 10)))
    grid.append(tile)
  }
  if (!grid.children.length) grid.append(el("p", "비교할 다른 작품이 없습니다."))
}
function render(data) {
  if (safe?.v5) {
    if (current) URL.revokeObjectURL(current.image)
    if (pairUrl) URL.revokeObjectURL(pairUrl)
    pairUrl = null
  }
  current = data
  const v = data.result.visual
  $("intro").hidden = true
  $("art").src = data.image
  $("art").hidden = false
  $("empty").hidden = true
  $("zoom").hidden = false
  $("name").textContent = data.name
  const dimensions = v.width + " × " + v.height + " px"
  $("credit").textContent = data.credit || dimensions
  if (data.credit) $("credit").append(el("span", "　·　" + dimensions, "dimensions"))
  $("save").disabled = false
  $("compareArt").removeAttribute("src")
  $("full").removeAttribute("src")
  $("comparison").hidden = true
  $("pairIntro").hidden = false
  for (const [i, b] of [...$("samples").children].entries()) b.setAttribute("aria-pressed", data.index === i)
  showProfile(v)
  showRanks(data.result)
  showTab(tab === "pair" ? "profile" : tab)
  related(list)
}
function compare(data) {
  const a = current.result.visual,
    b = data.result.visual
  const score =
    a.low_information || b.low_information
      ? null
      : Math.max(-1, Math.min(1, dot(data.vector, current.vector)))
  current.result.comparison = { style_cosine: score, visual: b, thumbnail: !!data.thumbnail }
  $("pairNote").textContent =
    (data.thumbnail ? "유사도는 원본 특징으로, 아래 수치 차이는 미리보기로 계산했습니다. " : "") +
    "차이는 비교 이미지에서 원본을 뺀 값입니다. 유사도는 −1에서 1 사이이며 1에 가까울수록 특징이 비슷합니다."
  if (safe?.v5) {
    if (pairUrl) URL.revokeObjectURL(pairUrl)
    pairUrl = data.image
  }
  $("compareArt").src = data.image
  $("compareName").textContent = data.name
  $("similarity").textContent = score === null ? "보류" : score.toFixed(3)
  $("changes").replaceChildren()
  for (const [key, name] of Object.entries(measures)) {
    const delta = Math.round(100 * (b[key] - a[key]))
    row($("changes"), name, (delta > 0 ? "+" : "") + delta + "%p")
  }
  $("comparison").hidden = false
  $("pairIntro").hidden = true
  showTab("pair")
  document.querySelector(".right").scrollIntoView({ block: "nearest" })
}
function validate(buf) {
  const bytes = new Uint8Array(buf),
    view = new DataView(buf)
  const tag = (start, len) => String.fromCharCode(...bytes.subarray(start, start + len))
  if (bytes[0] === 255 && bytes[1] === 216 && bytes[2] === 255) return
  const png = bytes[0] === 137 && tag(1, 3) === "PNG",
    webp = tag(0, 4) === "RIFF" && tag(8, 4) === "WEBP"
  if (!png && !webp) throw Error("JPEG, PNG, WebP 이미지만 지원합니다.")
  for (let i = png ? 8 : 12; i + 8 <= bytes.length; ) {
    const label = tag(i + (png ? 4 : 0), 4)
    if (label === "acTL" || label === "ANIM" || label === "ANMF")
      throw Error("움직이는 이미지는 지원하지 않습니다.")
    const len = view.getUint32(i + (png ? 0 : 4), webp)
    i += len + (png ? 12 : 8 + (len % 2))
  }
}
async function openPicture(item, pair = false) {
  const seq = ++revision
  let transientUrl
  $("error").hidden = true
  try {
    let { image, name, index, credit, id } = item
    if (item instanceof File) {
      if (item.size > 24 * 1024 * 1024) throw Error("24 MiB 이하의 이미지를 선택하세요.")
      const bytes = await item.arrayBuffer()
      validate(bytes)
      if (globalThis.crypto?.subtle)
        id = Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256", bytes)), (x) =>
          x.toString(16).padStart(2, "0"),
        ).join("")
      if (safe?.v5) image = transientUrl = URL.createObjectURL(item)
      else
        image = await new Promise((resolve, reject) => {
          const reader = new FileReader()
          reader.onload = () => resolve(reader.result)
          reader.onerror = () => reject(Error("파일을 읽을 수 없습니다."))
          reader.readAsDataURL(item)
        })
    }
    // Match Pillow: orient the pixels, but don't remap the embedded ICC profile.
    let im
    if (item instanceof File && typeof createImageBitmap === "function") {
      im = await createImageBitmap(item, {
        colorSpaceConversion: "none",
        imageOrientation: "from-image",
      })
    } else {
      im = new Image()
      im.src = image
      await im.decode()
    }
    if (seq !== revision) {
      im.close?.()
      return
    }
    const canvas = el("canvas")
    if (im.width * im.height > 20000000) {
      im.close?.()
      throw Error("2천만 픽셀 이하의 이미지를 선택하세요.")
    }
    canvas.width = im.width
    canvas.height = im.height
    const ctx = canvas.getContext("2d", { alpha: false, willReadFrequently: true })
    ctx.fillStyle = "white"
    ctx.fillRect(0, 0, canvas.width, canvas.height)
    ctx.drawImage(im, 0, 0)
    im.close?.()
    const pixels = ctx.getImageData(0, 0, canvas.width, canvas.height)
    const f = extract(pixels)
    canvas.width = canvas.height = 0
    const data = {
      name,
      image,
      index,
      credit,
      vector: safe ? unitDescriptor(f.raw) : item.vector || encode(model, f.raw),
      thumbnail: !!item.vector,
      result: safe ? safeResult(f.visual, id) : predict(model, f, id),
    }
    if (safe?.vision) globalThis.v3Prepare?.(data, pixels, f.raw, id, pair && !!current)
    if (pair && current) compare(data)
    else {
      if (safe && !safe.standalone && data.result.reason === "model_required") {
        if (safe.v5) data.file = item
        else data.tensor = prepareKaloscope(pixels)
        if (danbooru && data.tensor) data.fullTensor = prepareKaloscope(pixels, true)
      }
      render(data)
      if (safe && !safe.standalone) runSafe(data)
    }
  } catch (error) {
    if (seq !== revision) return
    $("error").textContent = error instanceof DOMException ? "이미지를 읽을 수 없습니다." : error.message
    $("error").hidden = false
    $("error").scrollIntoView({ block: "nearest" })
  } finally {
    if (transientUrl && current?.image !== transientUrl && pairUrl !== transientUrl)
      URL.revokeObjectURL(transientUrl)
  }
}
for (const b of document.querySelectorAll("[data-tab]")) b.onclick = () => showTab(b.dataset.tab)
for (const b of document.querySelectorAll("[data-list]")) b.onclick = () => related(b.dataset.list)
$("upload").onclick = $("empty").onclick = () => $("file").click()
$("compareUpload").onclick = () => $("second").click()
for (const id of ["file", "second"])
  $(id).onchange = (e) => {
    const file = e.target.files[0]
    if (file) openPicture(file, id === "second")
    e.target.value = ""
  }
$("colors").onclick = () => copy(current.result.visual.palette.map((e) => e.hex).join(" "))
$("save").onclick = () => {
  const link = el("a")
  link.href = URL.createObjectURL(
    new Blob([JSON.stringify(current.result, null, 2)], { type: "application/json" }),
  )
  link.download = "lunaru-analysis.json"
  link.click()
  setTimeout(() => URL.revokeObjectURL(link.href), 1500)
}
$("zoom").onclick = $("art").onclick = () => {
  $("full").src = current.image
  $("viewer").showModal()
}
$("viewer").onclick = () => $("viewer").close()
document.ondragover = (e) => {
  e.preventDefault()
  $("drop").hidden = false
}
document.ondragleave = (e) => {
  if (!e.relatedTarget) $("drop").hidden = true
}
document.ondrop = (e) => {
  e.preventDefault()
  $("drop").hidden = true
  if (e.dataTransfer.files[0]) openPicture(e.dataTransfer.files[0])
}
for (const [index, sample] of samples.entries()) {
  const b = el("button"),
    im = el("img")
  im.alt = sample.name
  im.src = sample.image
  b.title = sample.name
  b.append(im)
  b.onclick = () => openPicture({ ...sample, index })
  $("samples").append(b)
}
if (samples.length) $("samples").firstChild.click()
