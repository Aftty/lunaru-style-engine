// A site tag ID and a model class ID are separate identifiers.
const danbooru = safe.source === "https://danbooru.donmai.us/tags"
const site = danbooru ? "Danbooru" : "Safebooru"
const tagIndex = new Map(Object.entries(safe.tags))
const tagAliases = new Map(danbooru ? Object.entries(safe.aliases) : [])
const safeNames = [...tagIndex.keys(), ...tagAliases.keys()]
let runner,
  loaded = false,
  serial = 0,
  moduleUrl,
  workerUrl
function unitDescriptor(raw) {
  const n = Math.sqrt(dot(raw, raw)) || 1
  return raw.map((x) => x / n)
}
function tagRecord(tag) {
  const url = new URL(danbooru ? "https://danbooru.donmai.us/posts" : "https://safebooru.donmai.us/posts")
  url.searchParams.set("tags", tag + " rating:g")
  return { tag, tag_id: tagIndex.get(tag), url: url.href }
}
function safeResult(visual, id) {
  const result = {
    engine: safe.version,
    source: safe.source,
    checked_utc: safe.checked_utc,
    visual,
    status: "unknown",
    reason: "model_required",
    score_type: null,
    candidates: [],
  }
  const match = safe.exact?.posts.find((post) => post.sha256 === id)
  if (visual.low_information) result.reason = "low_information"
  else if (!globalThis.crypto?.subtle) result.reason = "unsupported"
  else if (match) {
    result.status = "exact_post"
    result.reason = null
    result.candidates = [{ ...tagRecord(safe.exact.tag), post_id: match.post_id, post_url: match.url }]
  }
  return result
}
function tagLine(entry) {
  const div = el("div", undefined, "tagLine"),
    a = el("a", entry.tag)
  a.href = entry.url
  a.rel = "noopener noreferrer"
  a.target = "_blank"
  a.title = site + " 일반 등급 검색"
  if (entry.rank) div.append(el("span", String(entry.rank), "rank"))
  div.append(a)
  if (entry.score !== undefined)
    div.append(
      el(
        "span",
        safe.v5 && entry.score < 0.0001 ? entry.score.toExponential(2) : entry.score.toFixed(4),
        "metric",
      ),
    )
  const btn = el("button", "복사")
  btn.setAttribute("aria-label", entry.tag + " 복사")
  btn.onclick = () => copy(entry.tag)
  div.append(btn)
  return div
}
function safeRanks(r) {
  $("status").textContent =
    { exact_post: "원본 일치", ranked: "AI 추정", running: "분석 중" }[r.status] || "판단 보류"
  $("reason").textContent =
    {
      low_information: "중앙부의 색 변화가 적거나 이미지가 너무 작습니다.",
      model_required: "일치하는 등록 원본이 없습니다. AI 추정을 사용하려면 아래에서 모델을 선택하세요.",
      no_clear_match: "최소 점수를 충족하는 뚜렷한 1순위가 없습니다.",
      view_disagreement: "중앙부와 전체 그림의 1순위가 일치하지 않아 보류했습니다.",
      print_reference: "판화 학습 표본과 시각적 특징이 비슷해 현대 작가 추천을 보류했습니다.",
      unverified_top_tag: "모델 1순위가 현재 작가 태그 목록에 없어 보류했습니다.",
      failed: "모델이 실행을 중단했습니다. 메모리와 브라우저 지원 여부를 확인하세요.",
      unsupported: "파일 해시를 확인할 수 없습니다. 보안 컨텍스트를 지원하는 브라우저에서 열어 주세요.",
      computing: "이 기기에서 작가 태그를 비교하고 있습니다.",
    }[r.reason] ||
    (r.status === "exact_post"
      ? "파일의 SHA-256이 일치한 게시물의 작가 태그입니다."
      : danbooru
        ? "중앙부와 전체 그림의 점수를 평균하고, 같은 작가의 별칭을 Danbooru 공식 태그로 합친 순위입니다."
        : "Safebooru 목록과 일치한 후보입니다. 숫자는 전체 모델의 원래 순위와 점수입니다.")
  $("candidates").replaceChildren(...r.candidates.map(tagLine))
  $("basis").replaceChildren()
  if (r.status === "ranked" && r.candidates.some((entry, i) => entry.rank !== i + 1))
    $("basis").textContent = "목록에 없는 태그의 순위는 건너뜁니다."
  if (r.status === "exact_post") {
    const c = r.candidates[0],
      link = el("a", "Safebooru #" + c.post_id + " ↗")
    link.href = c.post_url
    link.target = "_blank"
    link.rel = "noopener noreferrer"
    $("basis").append(link)
  }
  if (safe.v5) drawV5(r)
  $("save").disabled = r.status === "running"
  globalThis.v3Refresh?.(r)
}
function artistScores(values, peak, total) {
  if (safe.v5) return topArtists(values, peak, total)
  const artists = new Map()
  // Iterate in class order so class_ids stay sorted and a tied group keeps the first ID.
  values.forEach((logit, id) => {
    const tag = safe.classes[id]
    // Unknown classes must compete independently, even if they all have a null name.
    const key = tag ?? id
    const score = Math.exp(logit - peak) / total
    const entry = artists.get(key)
    if (!entry) {
      artists.set(key, { tag, class_id: id, score })
      return
    }
    entry.class_ids ??= [entry.class_id]
    entry.class_ids.push(id)
    entry.score += score
    if (logit > values[entry.class_id]) entry.class_id = id
  })
  return [...artists.values()].sort((a, b) => b.score - a.score)
}
function viewWinner(values) {
  const peak = values.reduce((a, b) => Math.max(a, b), -Infinity)
  const total = values.reduce((n, v) => n + Math.exp(v - peak), 0)
  const [top, next] = artistScores(values, peak, total)
  if (!top.tag || (next && top.score - next.score <= 1e-7)) return null
  return { ...tagRecord(top.tag), ...top }
}
function applyScores() {
  if (!current?.logits) return
  const r = current.result,
    values = current.logits
  const limit = Number($("topk").value),
    min = Math.min(1, Math.max(0, Number($("cutoff").value) || 0))
  const peak = values.reduce((a, b) => Math.max(a, b), -Infinity),
    total = values.reduce((n, v) => n + Math.exp(v - peak), 0)
  Object.assign(r, {
    status: "unknown",
    reason: "no_clear_match",
    score_type: danbooru ? "artist_softmax_not_authorship_probability" : "softmax_not_authorship_probability",
    model: "Kaloscope 2.0 ONNX",
    limit,
    min_score: min,
    candidates: [],
  })
  delete r.view_candidates
  let rows
  if (danbooru) {
    r.views = safe.v5 && !current.viewWinners ? 1 : 2
    r.agreement_only = safe.v5 ? $("mode").value === "strict" : Boolean($("agreementOnly").checked)
    if (safe.print_guard?.vectors.some((x) => dot(current.vector, x) >= safe.print_guard.threshold)) {
      r.reason = "print_reference"
      return safeRanks(r)
    }
    rows = safe.v5
      ? (current.topRows ??= artistScores(values, peak, total))
      : artistScores(values, peak, total)
    if (rows.length > 1 && rows[0].score - rows[1].score <= 1e-7) return safeRanks(r)
  } else {
    const ids = Array.from(values.keys()).sort((a, b) => values[b] - values[a])
    if (peak - values[ids[1]] <= 1e-7) return safeRanks(r)
    rows = ids.slice(0, limit).map((id) => ({
      tag: safe.classes[id],
      class_id: id,
      score: Math.exp(values[id] - peak) / total,
    }))
  }
  if (rows[0].score < min) return safeRanks(r)
  if (!rows[0].tag) r.reason = "unverified_top_tag"
  else {
    if (danbooru && current.viewWinners) {
      const [center, full] = current.viewWinners
      if (r.agreement_only && (center?.tag !== rows[0].tag || full?.tag !== rows[0].tag)) {
        r.reason = "view_disagreement"
        return safeRanks(r)
      }
      r.view_candidates = {
        center: center && center.score >= min ? center : null,
        full: full && full.score >= min ? full : null,
      }
    }
    r.status = "ranked"
    r.reason = null
    rows.slice(0, limit).forEach((row, k) => {
      if (row.tag && row.score >= min) r.candidates.push({ ...tagRecord(row.tag), ...row, rank: k + 1 })
    })
  }
  safeRanks(r)
}
function runSafe(data) {
  if (!loaded || !data || !["model_required", "failed"].includes(data.result.reason)) return
  if (safe.v5) return runV5(data)
  if (!data.tensor || (danbooru && !data.fullTensor)) {
    data.result.reason = "no_clear_match"
    safeRanks(data.result)
    return
  }
  data.job = ++serial
  Object.assign(data.result, { status: "running", reason: "computing", candidates: [] })
  safeRanks(data.result)
  runner.watchdog?.()
  runner.postMessage({ pixels: data.tensor, fullPixels: data.fullTensor, serial })
}
let epoch = 0
let inferenceTimeout
function unload(message, failed = false) {
  ++epoch
  clearTimeout(inferenceTimeout)
  runner?.terminate()
  runner = null
  loaded = false
  if (workerUrl) URL.revokeObjectURL(workerUrl)
  if (moduleUrl) URL.revokeObjectURL(moduleUrl)
  $("modelState").textContent = message
  $("chooseModel").textContent = "모델 선택"
  $("setup").hidden = false
  if (safe.v5) modelPanel(false)
  if (current?.result.status === "running" || current?.logits) {
    delete current.topRows
    delete current.logits
    delete current.viewWinners
    const r = current.result
    for (const key of [
      "views",
      "view_candidates",
      "agreement_only",
      "model",
      "min_score",
      "limit",
      "runtime",
    ])
      delete r[key]
    Object.assign(r, safeResult(r.visual))
    if (safe.v5) clearV5(r)
    if (failed) r.reason = "failed"
    safeRanks(r)
  }
}
function decodeBinary(text) {
  if (Uint8Array.fromBase64) return Uint8Array.fromBase64(text)
  const s = atob(text),
    bytes = new Uint8Array(s.length)
  for (let i = 0; i < s.length; i++) bytes[i] = s.charCodeAt(i)
  return bytes
}

// Store only a verified user-selected model. Never persist query images or filenames.
function weightCache(action, file) {
  return new Promise((resolve, reject) => {
    const open = indexedDB.open(safe.v5 ? "lunaru-kaloscope-v5" : "lunaru-kaloscope-v3", 1)
    open.onupgradeneeded = () => open.result.createObjectStore("models")
    open.onerror = () => reject(open.error)
    open.onsuccess = () => {
      const db = open.result
      try {
        const tx = db.transaction("models", action === "get" ? "readonly" : "readwrite")
        const store = tx.objectStore("models")
        const req = action === "put" ? store.put(file.slice(), "active") : store[action]("active")
        tx.oncomplete = () => resolve(req.result)
        tx.onabort = () => reject(tx.error)
      } catch (err) {
        reject(err)
      } finally {
        db.close()
      }
    }
  })
}
async function saveWeight(file) {
  $("cacheStatus").textContent = "브라우저에 모델 저장 중…"
  $("forgetModel").disabled = true
  try {
    await weightCache("put", file)
    $("cacheStatus").textContent = "다음 방문 시 저장한 모델을 불러옵니다."
    $("forgetModel").hidden = false
    $("rememberModel").checked = false
  } catch {
    $("cacheStatus").textContent = "새 모델 저장 실패 · 브라우저의 여유 공간과 권한을 확인하세요."
  } finally {
    $("forgetModel").disabled = false
  }
}
$("forgetModel").onclick = async () => {
  try {
    await weightCache("delete")
    $("cacheStatus").textContent = "브라우저 저장본을 삭제했습니다."
    $("forgetModel").hidden = true
    $("rememberModel").checked = false
  } catch {
    $("cacheStatus").textContent = "저장본을 삭제할 수 없습니다. 브라우저 설정을 확인하세요."
  }
}
async function restoreWeight() {
  const initial = epoch
  try {
    const file = await weightCache("get")
    if (!file || epoch !== initial) return
    $("forgetModel").hidden = false
    $("cacheStatus").textContent = "브라우저에 저장된 모델"
    loadModel(file, true)
  } catch {
    $("rememberModel").disabled = true
    $("cacheStatus").textContent = "저장이 지원되지 않아 파일을 직접 선택해야 합니다."
  }
}
function loadModel(file, restored = false, retry = false) {
  if (!file || runner) return
  const entry = Object.entries(safe.weights).find(([, spec]) => spec.size === file.size)
  if (!entry) return unload("지원하는 Kaloscope 2.0 모델의 크기와 다릅니다.")
  if (!globalThis.crypto?.subtle) return unload("파일 검증을 지원하는 브라우저에서 열어 주세요.")
  const [precision, spec] = entry
  const remember = !restored && $("rememberModel").checked
  ++epoch
  let gpu = !!safe.gpu && !$("forceWasm").checked && !retry
  function failed(message, invalid = false) {
    if (!gpu || invalid) return unload(message, true)
    // A fresh worker frees device memory and avoids reusing a failed ORT instance.
    unload(message)
    loadModel(file, restored, true)
  }
  try {
    const blobUrl = (body) => URL.createObjectURL(new Blob([body], { type: "text/javascript" }))
    workerUrl = blobUrl(safe.worker)
    runner = new Worker(workerUrl, { type: "module" })
    $("modelState").textContent = retry ? "WebGPU 사용 불가 · WASM 전환 중…" : "파일 확인 및 모델 준비 중…"
    $("chooseModel").textContent = "중지"
    $("setup").hidden = true
    const active = runner
    function start(useGpu) {
      gpu = useGpu
      clearTimeout(inferenceTimeout)
      const runtime = gpu ? safe.gpu : safe
      moduleUrl = blobUrl(decodeBinary(runtime.runtime))
      const binary = decodeBinary(gpu ? runtime.gzip : safe.wasm)
      active.postMessage(
        {
          file,
          moduleUrl,
          binary,
          hash: spec.sha256,
          header: spec.header,
          gpu,
          compressed: gpu || safe.compressed,
        },
        [binary.buffer],
      )
      if (gpu) inferenceTimeout = setTimeout(() => failed("GPU 초기화 시간 초과"), 60000)
    }
    active.onerror = () =>
      active === runner && failed("모델 실행에 실패했습니다. 브라우저 지원과 여유 메모리를 확인하세요.")
    active.onmessage = ({ data }) => {
      if (active !== runner) return
      if (data.error) return failed("실행 오류 · " + data.error, data.invalid)
      if ("gpu" in data) {
        try {
          start(data.gpu)
        } catch (err) {
          failed(err.message)
        }
        return
      }
      if (data.ready) {
        clearTimeout(inferenceTimeout)
        loaded = true
        active.offscreen = data.offscreen
        active.mode = { provider: gpu ? "webgpu+wasm" : "wasm", precision, fallback: retry }
        $("modelState").textContent =
          "모델 준비 완료 · " + precision.toUpperCase() + (gpu ? " · WebGPU + WASM" : " · WASM")
        $("chooseModel").textContent = "모델 해제"
        if (safe.v5) modelPanel(true)
        if (remember) saveWeight(file)
        runSafe(current)
      } else if (current && data.serial === current.job) {
        clearTimeout(inferenceTimeout)
        if (data.empty) {
          current.result.status = "unknown"
          current.result.reason = "low_information"
          return safeRanks(current.result)
        }
        if (safe.v5) current.completed = performance.now()
        current.result.runtime = active.mode
        delete current.topRows
        current.logits = data.scores
        current.viewWinners = data.full ? [data.center, data.full].map(viewWinner) : null
        applyScores()
      }
    }
    if (gpu) {
      active.watchdog = () => {
        clearTimeout(inferenceTimeout)
        if (gpu) inferenceTimeout = setTimeout(() => failed("GPU 추론 시간 초과"), 60000)
      }
      inferenceTimeout = setTimeout(() => failed("GPU 확인 시간 초과"), 5000)
      active.postMessage({ probe: true, mobile: !!spec.header })
    } else start(false)
  } catch (e) {
    failed("모델 준비에 실패했습니다. " + e.message)
  }
}
function searchTags() {
  const term = $("tagQuery").value.trim().toLowerCase().replace(/\s+/g, "_")
  const matches = term
    ? safeNames
        .filter((n) => n.includes(term))
        .sort((a, b) => Number(b.startsWith(term)) - Number(a.startsWith(term)) || a.length - b.length)
    : []
  const names = [...new Set(matches.map((n) => tagAliases.get(n) ?? n))]
  $("tagList").replaceChildren(
    ...names.slice(0, 8).map((t) => {
      const line = tagLine(tagRecord(t))
      if (safe.v5) line.querySelector("a").after(el("small", groups5.has(t) ? "분류 가능" : "검색 전용"))
      return line
    }),
  )
  $("tagCount").textContent = term
    ? "검색 결과 " + names.length.toLocaleString("ko") + "개" + (names.length > 8 ? " · 첫 8개 표시" : "")
    : "작가 태그 " +
      tagIndex.size.toLocaleString("ko") +
      (danbooru
        ? "개 · 별칭 " + tagAliases.size.toLocaleString("ko") + "개 · 자동 분류 "
        : "개 · 모델과 일치 ") +
      (safe.artists || safe.classes.filter(Boolean).length).toLocaleString("ko") +
      "개"
}
$("chooseModel").onclick = () => (runner ? unload("모델을 해제했습니다.") : $("weights").click())
$("weights").onchange = (e) => {
  loadModel(e.target.files[0])
  e.target.value = ""
}
if (!safe.v5) {
  $("agreementControl").hidden = !danbooru
  $("agreementOnly").onchange = $("cutoff").onchange = $("topk").onchange = applyScores
}
$("tagQuery").oninput = searchTags
$("about").textContent = "Lunaru · " + site + " " + safe.checked_utc
if (danbooru) $("tagLabel").textContent = "Danbooru 작가 태그·별칭 검색"
$("warning").textContent =
  "태그와 점수만으로 원작자를 확인할 수 없습니다. 외부 링크는 직접 누를 때만 열립니다."
$("modelState").textContent = "AI 추정에 사용할 로컬 파일을 선택하세요."
$("pairIntro").textContent = "두 번째 이미지를 열어 색감과 선의 특징을 비교하세요."
$("intro").textContent = "이미지를 열면 분석을 시작합니다."
$("intro").hidden = true
$("status").textContent = site
$("reason").textContent =
  "이미지를 열면 등록 원본 " +
  safe.exact?.posts.length +
  "점과 대조합니다. 다른 그림은 모델을 선택해 작가 태그를 추정할 수 있습니다."
searchTags()
showTab("ranking")
if (safe.weights && !safe.v5) restoreWeight()
