// The tag ID belongs to Safebooru. Class IDs address the original model only.
const tagIndex = new Map(Object.entries(safe.tags))
const safeNames = [...tagIndex.keys()]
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
  const url = new URL("https://safebooru.donmai.us/posts")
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
  const match = safe.exact.posts.find((post) => post.sha256 === id)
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
  a.title = "Safebooru 일반 등급 검색"
  if (entry.rank) div.append(el("span", String(entry.rank), "rank"))
  div.append(a)
  if (entry.score !== undefined) div.append(el("span", entry.score.toFixed(4), "metric"))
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
      unverified_top_tag: "모델 1순위가 현재 작가 태그 목록에 없어 보류했습니다.",
      failed: "모델이 실행을 중단했습니다. 메모리와 브라우저 지원 여부를 확인하세요.",
      unsupported: "파일 해시를 확인할 수 없습니다. 보안 컨텍스트를 지원하는 브라우저에서 열어 주세요.",
      computing: "이 기기에서 작가 태그를 비교하고 있습니다.",
    }[r.reason] ||
    (r.status === "exact_post"
      ? "파일의 SHA-256이 일치한 게시물의 작가 태그입니다."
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
  $("save").disabled = r.status === "running"
}
function applyScores() {
  if (!current?.logits) return
  const r = current.result,
    values = current.logits
  const limit = Number($("topk").value),
    min = Number($("cutoff").value)
  const ids = Array.from(values.keys()).sort((a, b) => values[b] - values[a])
  const peak = values[ids[0]],
    total = values.reduce((n, v) => n + Math.exp(v - peak), 0)
  const tags = safe.classes
  Object.assign(r, {
    status: "unknown",
    reason: "no_clear_match",
    score_type: "softmax_not_authorship_probability",
    model: "Kaloscope 2.0 ONNX",
    limit,
    min_score: min,
    candidates: [],
  })
  if (peak - values[ids[1]] > 1e-7 && 1 / total >= min) {
    if (!tags[ids[0]]) r.reason = "unverified_top_tag"
    else {
      r.status = "ranked"
      r.reason = null
      ids.slice(0, limit).forEach((i, k) => {
        const score = Math.exp(values[i] - peak) / total
        if (tags[i] && score >= min)
          r.candidates.push({ ...tagRecord(tags[i]), class_id: i, rank: k + 1, score })
      })
    }
  }
  safeRanks(r)
}
function runSafe(data) {
  if (!loaded || !data || !["model_required", "failed"].includes(data.result.reason)) return
  if (!data.tensor) {
    data.result.reason = "no_clear_match"
    safeRanks(data.result)
    return
  }
  data.job = ++serial
  Object.assign(data.result, { status: "running", reason: "computing", candidates: [] })
  safeRanks(data.result)
  runner.postMessage({ pixels: data.tensor, serial })
}
function unload(message, failed = false) {
  runner?.terminate()
  runner = null
  loaded = false
  if (workerUrl) URL.revokeObjectURL(workerUrl)
  if (moduleUrl) URL.revokeObjectURL(moduleUrl)
  $("modelState").textContent = message
  $("chooseModel").textContent = "모델 선택"
  $("setup").hidden = false
  if (current?.result.status === "running" || current?.logits) {
    delete current.logits
    const { comparison } = current.result
    current.result = safeResult(current.result.visual)
    if (failed) current.result.reason = "failed"
    if (comparison) current.result.comparison = comparison
    safeRanks(current.result)
  }
}
function decodeBinary(text) {
  const s = atob(text),
    bytes = new Uint8Array(s.length)
  for (let i = 0; i < s.length; i++) bytes[i] = s.charCodeAt(i)
  return bytes
}
function loadModel(file) {
  if (!file) return
  if (file.size !== 733886867) return unload("Kaloscope 2.0 원본 ONNX 파일의 크기와 다릅니다.")
  if (!globalThis.crypto?.subtle) return unload("파일 검증을 지원하는 브라우저에서 열어 주세요.")
  try {
    const blobUrl = (body) => URL.createObjectURL(new Blob([body], { type: "text/javascript" }))
    workerUrl = blobUrl(safe.worker)
    moduleUrl = blobUrl(decodeBinary(safe.runtime))
    runner = new Worker(workerUrl, { type: "module" })
    $("modelState").textContent = "파일 확인 및 모델 준비 중…"
    $("chooseModel").textContent = "중지"
    $("setup").hidden = true
    const active = runner
    runner.onerror = () =>
      active === runner &&
      unload("모델을 실행할 수 없습니다. 브라우저 지원과 여유 메모리를 확인하세요.", true)
    runner.onmessage = ({ data }) => {
      if (active !== runner) return
      if (data.error) return unload("실행 오류 · " + data.error, true)
      if (data.ready) {
        loaded = true
        $("modelState").textContent = "모델 준비 완료 · WASM"
        $("chooseModel").textContent = "모델 해제"
        runSafe(current)
      } else if (data.serial === current?.job) {
        current.logits = data.scores
        applyScores()
      }
    }
    const binary = decodeBinary(safe.wasm)
    runner.postMessage({ file, moduleUrl, binary, hash: safe.hash }, [binary.buffer])
  } catch (e) {
    unload("모델 준비에 실패했습니다. " + e.message)
  }
}
function searchTags() {
  const term = $("tagQuery").value.trim().toLowerCase().replace(/\s+/g, "_")
  const names = term
    ? safeNames
        .filter((n) => n.includes(term))
        .sort((a, b) => Number(b.startsWith(term)) - Number(a.startsWith(term)) || a.length - b.length)
    : []
  $("tagList").replaceChildren(...names.slice(0, 8).map((t) => tagLine(tagRecord(t))))
  $("tagCount").textContent = term
    ? "검색 결과 " + names.length.toLocaleString("ko") + "개" + (names.length > 8 ? " · 첫 8개 표시" : "")
    : "작가 태그 " +
      tagIndex.size.toLocaleString("ko") +
      "개 · 모델과 일치 " +
      safe.classes.filter(Boolean).length.toLocaleString("ko") +
      "개"
}
$("chooseModel").onclick = () => (runner ? unload("모델을 해제했습니다.") : $("weights").click())
$("weights").onchange = (e) => {
  loadModel(e.target.files[0])
  e.target.value = ""
}
$("cutoff").onchange = $("topk").onchange = applyScores
$("tagQuery").oninput = searchTags
$("about").textContent = "Lunaru · Safebooru " + safe.checked_utc
$("warning").textContent =
  "태그와 점수만으로 원작자를 확인할 수 없습니다. 외부 링크는 직접 누를 때만 열립니다."
$("modelState").textContent = "AI 추정에 사용할 로컬 파일을 선택하세요."
$("pairIntro").textContent = "두 번째 이미지를 열어 색감과 선의 특징을 비교하세요."
$("intro").textContent = "이미지를 열면 분석을 시작합니다."
$("intro").hidden = true
$("status").textContent = "Safebooru"
$("reason").textContent =
  "이미지를 열면 등록 원본 " +
  safe.exact.posts.length +
  "점과 대조합니다. 다른 그림은 모델을 선택해 작가 태그를 추정할 수 있습니다."
searchTags()
showTab("ranking")
