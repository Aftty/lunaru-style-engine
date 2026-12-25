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
function configureProfiles() {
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
}
