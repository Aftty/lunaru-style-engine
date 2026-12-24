// Independent Safebooru mode. No external classifier or file-ID label lookup.
const tagIndex = new Map(Object.entries(safe.tags))
const tagAliases = new Map()
const trained = safe.vision.labels
const namesV4 = Array.from(tagIndex.keys())
const profileKey = "lunaru.vision.4.refs." + safe.vision.sha256
function unitDescriptor(a) {
  const norm = Math.sqrt(dot(a, a)) || 1
  return a.map((x) => x / norm)
}
function decodeBinary(s) {
  if (Uint8Array.fromBase64) return Uint8Array.fromBase64(s)
  return Uint8Array.from(atob(s), (ch) => ch.charCodeAt(0))
}
function safeResult(visual) {
  return {
    model: "Lunaru Vision 4",
    engine: safe.version,
    source: safe.source,
    model_sha256: safe.vision.sha256,
    visual,
    score_type: "ranking_only",
    registered: trained.length,
    status: visual.low_information ? "unknown" : "running",
    candidates: [],
  }
}
function safeRanks(r) {
  globalThis.v3Refresh?.(r)
}
function record(tag) {
  const url = new URL("https://safebooru.donmai.us/posts")
  url.searchParams.set("tags", tag + " rating:g")
  return { tag, tag_id: tagIndex.get(tag), url: url.href }
}
function classifyV4(s, d, id) {
  const net = safe.vision
  const rank = (v) => Array.from(v.keys()).sort((a, b) => v[b] - v[a])
  const order = rank(s),
    nearest = rank(d)
  const winner = order[0],
    top = s[winner],
    margin = top - s[order[1]]
  const threshold = net.thresholds[winner]
  const metric = d[nearest[0]] + 0.5 * margin
  const accept =
    top > 0 && margin > 1e-6 && metric >= threshold && net.works[nearest[0]].artist === trained[winner]
  const candidates = accept
    ? order
        .slice(0, 5)
        .filter((i) => s[i] > 0)
        .map((i, k) => ({ ...record(trained[i]), score: s[i], rank: k + 1 }))
    : []
  const related = nearest
    .filter((i) => net.works[i].id !== id)
    .slice(0, 5)
    .map((i) => ({ ...net.works[i], similarity: d[i] }))
  return {
    training_file: net.works.some((w) => w.id === id),
    status: accept ? "ranked" : "unknown",
    reason: accept ? null : "outside_reference",
    threshold,
    confidence_metric: metric,
    candidates,
    related,
  }
}
function tagEntry(tag, score) {
  const box = el("div", undefined, "tagLine"),
    a = el("a", tag)
  Object.assign(a, { href: record(tag).url, rel: "noopener noreferrer", target: "_blank" })
  box.append(a)
  if (score !== undefined) box.append(el("span", score.toFixed(3), "metric"))
  else if (trained.includes(tag)) box.append(el("small", "학습됨"))
  const b = el("button", "복사")
  b.onclick = () => copy(tag)
  box.append(b)
  return box
}
function readProfiles() {
  const rows = JSON.parse(localStorage.getItem(profileKey) || "[]")
  if (
    !Array.isArray(rows) ||
    rows.some(
      (r) =>
        !tagIndex.has(r.tag) ||
        typeof r.source !== "string" ||
        !/^[a-f0-9]{64}$/.test(r.id) ||
        !Array.isArray(r.z) ||
        r.z.length !== safe.vision.dimensions ||
        !r.z.every(Number.isFinite) ||
        Math.abs(dot(r.z, r.z) - 1) > 0.001,
    )
  )
    throw Error("invalid reference")
  return rows.slice(0, 120)
}
function renderProfiles() {
  const target = $("profiles")
  target.replaceChildren()
  $("enrol").disabled = !current?.embedding || !current.digest
  $("libraryCount").textContent = ""
  let rows
  try {
    rows = readProfiles()
  } catch {
    target.textContent = "저장소를 열 수 없습니다."
    return
  }
  $("libraryCount").textContent = rows.length + "점"
  const groups = new Map()
  for (const r of rows) {
    if (!groups.has(r.tag)) groups.set(r.tag, [])
    groups.get(r.tag).push(r)
  }
  const entries = []
  for (const [tag, items] of groups) {
    const other = items.filter((r) => r.id !== current?.digest)
    const avg = new Float32Array(safe.vision.dimensions)
    for (const r of other)
      r.z.forEach((v, i) => {
        avg[i] += v
      })
    const score = other.length && current?.embedding ? dot(current.embedding, unitDescriptor(avg)) : null
    entries.push({ tag, items, score })
  }
  entries.sort((a, b) => (b.score ?? -2) - (a.score ?? -2))
  for (const { tag, items, score } of entries) {
    const slot = el("details")
    slot.append(
      el(
        "summary",
        tag + " · " + items.length + "점" + (score === null ? "" : " · 유사도 " + score.toFixed(3)),
      ),
    )
    for (const r of items) {
      const line = el("div", r.source + " · " + r.id.slice(0, 8)),
        b = el("button", "삭제")
      b.onclick = () => {
        if (!confirm("저장한 참조 한 점을 삭제할까요?")) return
        try {
          localStorage.setItem(profileKey, JSON.stringify(readProfiles().filter((a) => a.id !== r.id)))
          renderProfiles()
        } catch {
          notify("삭제 실패")
        }
      }
      line.append(b)
      slot.append(line)
    }
    target.append(slot)
  }
}
function paintV4(r) {
  const status = {
    unknown: "판단 보류",
    ranked: "참고 후보",
    running: "분석 중",
    low_information: "정보 부족",
    unavailable: "실행 불가",
  }
  $("visionStatus").textContent = status[r.status]
  $("visionInfo").textContent = {
    unknown: "등록 작품과의 유사도 또는 분류 근거가 부족해 후보를 보류했습니다.",
    ranked: "학습한 " + trained.length + "명 안에서 비교한 순위입니다. 점수는 작가일 확률을 뜻하지 않습니다.",
    running: "선, 색과 질감 특징을 비교하고 있습니다.",
    low_information: "색 변화가 적거나 이미지가 너무 작습니다.",
    unavailable: "WASM, gzip과 파일 해시 검증을 지원하는 브라우저에서 열어주세요.",
  }[r.status]
  if (r.training_file) $("visionInfo").textContent += " 학습에 사용한 파일이므로 점수가 높을 수 있습니다."
  $("visionCandidates").replaceChildren(...(r.candidates || []).map((c) => tagEntry(c.tag, c.score)))
  $("visionRelated").hidden = !r.related?.length
  $("visionWorks").replaceChildren()
  for (const w of r.related || []) {
    const a = el("a", w.title + " · " + w.artist + " · " + w.similarity.toFixed(3))
    Object.assign(a, { href: w.post, rel: "noopener noreferrer", target: "_blank" })
    $("visionWorks").append(a)
  }
  $("enrolConsent").checked = false
  $("enrolStatus").textContent = ""
  renderProfiles()
}
function configureV4() {
  $("visionBox").querySelector("em").textContent = "4"
  $("visionRelated").querySelector("summary").textContent = "가까운 학습 작품 · Safebooru"
  $("visionInfo").textContent =
    "이미지를 열면 이 기기에서 바로 분석합니다. 현재 작가 " + trained.length + "명을 학습한 실험 모델입니다."
  $("ranking").querySelector("#visionBox + .row h2").textContent = "학습한 작가 태그"
  $("candidates").replaceChildren(...trained.map((n) => tagEntry(n)))
  $("warning").textContent =
    "검색 가능한 태그 중 위 작가만 자동 분류합니다. 색감과 캐릭터가 비슷한 다른 작가의 작품을 잘못 추천할 수 있습니다."
  $("tagCount").textContent =
    tagIndex.size.toLocaleString("ko") + "개 검색 가능 · 등록 작가 " + trained.length + "명"
  $("tagQuery").oninput = () => {
    const q = $("tagQuery").value.trim().toLowerCase().replace(/\s+/g, "_")
    const matches = q
      ? namesV4
          .filter((t) => t.includes(q))
          .sort((a, b) => Number(b.startsWith(q)) - Number(a.startsWith(q)) || a.length - b.length)
      : []
    $("tagList").replaceChildren(...matches.slice(0, 8).map((n) => tagEntry(n)))
    $("tagCount").textContent =
      (q ? "검색 결과 " + matches.length : namesV4.length.toLocaleString("ko") + "개 검색 가능") +
      " · 등록 작가 " +
      trained.length +
      "명"
  }
  $("enrol").onclick = () => {
    const tag = $("enrolTag").value.trim().toLowerCase().replace(/\s+/g, "_")
    const source = $("enrolSource").value.trim()
    const msg = (t) => {
      $("enrolStatus").textContent = t
    }
    if (!current?.embedding || !current.digest || !tagIndex.has(tag) || !source || !$("enrolConsent").checked)
      return msg("이미지, 작가 태그, 출처와 권한을 확인하세요.")
    try {
      const rows = readProfiles()
      if (rows.length >= 120) return msg("등록 한도 120점에 도달했습니다.")
      if (rows.some((i) => i.id === current.digest)) return msg("이미 등록한 파일입니다.")
      rows.push({ tag, source, id: current.digest, z: current.embedding })
      localStorage.setItem(profileKey, JSON.stringify(rows))
      $("enrolConsent").checked = false
      $("enrolSource").value = ""
      renderProfiles()
      msg("참조에 등록했습니다. 같은 파일은 비교에서 제외합니다.")
    } catch {
      msg("브라우저 저장 공간을 확인하세요.")
    }
  }
  $("eraseArtists").onclick = () => {
    if (!confirm("개인 작가 자료를 모두 삭제할까요?")) return
    try {
      localStorage.removeItem(profileKey)
      renderProfiles()
      $("enrolStatus").textContent = "삭제했습니다."
    } catch {
      notify("삭제 실패")
    }
  }
  renderProfiles()
  showTab("ranking")
}
