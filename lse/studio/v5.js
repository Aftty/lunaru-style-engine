// Fixed group layout, reused across images. Preserve independent unknown classes.
const profileKey = "lunaru.vision.5.visual-300"
const groups5 = new Map()
const pool5 = new Uint16Array(safe.classes.length)
const sums5 = new Float64Array(pool5.length)
const best5 = new Uint16Array(pool5.length)
const multi5 = new Map()
safe.classes.forEach((tag, i) => {
  const first = tag == null ? i : (groups5.get(tag) ?? i)
  if (tag && first === i) groups5.set(tag, i)
  pool5[i] = first
  if (first !== i) {
    if (!multi5.has(first)) multi5.set(first, [first])
    multi5.get(first).push(i)
  }
})
if (groups5.size !== safe.artists) throw Error("작가 태그 매핑 오류")
function topArtists(values, peak, total) {
  sums5.fill(0)
  for (let i = 0; i < values.length; i++) {
    const first = pool5[i]
    sums5[first] += Math.exp(values[i] - peak) / total
    if (i === first || values[i] > values[best5[first]]) best5[first] = i
  }
  // Insertion into a bounded list preserves class order on ties.
  const top = []
  for (let i = 0; i < values.length; i++) {
    if (pool5[i] !== i || (top.length === 25 && sums5[i] <= sums5[top[24]])) continue
    let k = top.length
    while (k && sums5[i] > sums5[top[k - 1]]) k--
    top.splice(k, 0, i)
    if (top.length > 25) top.pop()
  }
  return top.map((i) => ({
    tag: safe.classes[i],
    score: sums5[i],
    class_id: best5[i],
    ...(multi5.has(i) ? { class_ids: multi5.get(i) } : {}),
  }))
}
function clearV5(r) {
  for (const k of [
    "coverage",
    "runtime",
    "model",
    "views",
    "view_candidates",
    "weak",
    "mode",
    "elapsed_ms",
    "model_sha256",
    "agreement_only",
    "limit",
    "min_score",
    "score_type",
  ])
    delete r[k]
}
function drawV5(r) {
  const ranked = r.status === "ranked"
  $("rankActions").hidden = !ranked
  $("status").setAttribute("role", "status")
  if (r.reason === "model_required") {
    $("reason").textContent = "모델을 선택하면 지금 연 이미지를 자동으로 분석합니다."
    $("status").textContent = "모델 필요"
  }
  if (r.views) {
    r.mode = $("mode").value
    r.weak = ranked && r.candidates[0].score < 0.05
    r.model_sha256 = safe.weights[r.runtime.precision].sha256
    r.coverage = { outputs: safe.classes.length, artist_tags: safe.artists }
    r.elapsed_ms = Math.round(current.completed - current.started)
    if (ranked) {
      $("reason").textContent = r.weak
        ? "1순위 점수가 낮습니다. 다른 작가의 작품일 수 있습니다."
        : "그림체가 비슷한 작가 태그 순위입니다."
      $("status").textContent =
        (r.weak ? "낮은 점수" : "분석 완료") + " · " + (r.elapsed_ms / 1000).toFixed(2) + "초"
      $("reason").classList.toggle("weak", r.weak)
    }
  }
  if (!ranked) $("reason").classList.remove("weak")
}
function runV5(data) {
  data.job = ++serial
  data.started = performance.now()
  delete data.topRows
  delete data.logits
  delete data.viewWinners
  clearV5(data.result)
  Object.assign(data.result, { status: "running", reason: "computing", candidates: [] })
  safeRanks(data.result)
  const dual = $("mode").value !== "fast"
  runner.watchdog?.()
  if (runner.offscreen) runner.postMessage({ image: data.file, dual, serial })
  else {
    const canvas = el("canvas"),
      im = $("art"),
      job = data.job
    im.decode()
      .then(() => {
        if (data !== current || data.job !== job || !loaded) return
        canvas.width = im.naturalWidth
        canvas.height = im.naturalHeight
        const ctx = canvas.getContext("2d", { alpha: false, willReadFrequently: true })
        ctx.fillStyle = "white"
        ctx.fillRect(0, 0, canvas.width, canvas.height)
        ctx.drawImage(im, 0, 0)
        const image = ctx.getImageData(0, 0, canvas.width, canvas.height)
        canvas.width = canvas.height = 0
        runner.postMessage({
          pixels: prepareKaloscope(image),
          fullPixels: dual ? prepareKaloscope(image, true) : null,
          dual,
          serial: job,
        })
      })
      .catch(() => {
        if (data === current && data.job === job && loaded) unload("이미지를 읽을 수 없습니다.", true)
      })
  }
}
function describeMode() {
  $("modeInfo").textContent = {
    fast: "중앙부만 한 번 분석합니다. 모바일에서 권장합니다.",
    balanced: "중앙부와 전체 그림을 각각 분석해 두 점수를 평균합니다.",
    strict: "중앙부와 전체 그림, 평균 점수의 1순위가 모두 같을 때만 표시합니다.",
  }[$("mode").value]
}
function rankOptions() {
  const x = $("cutoff")
  const n = Number(x.value)
  x.value = String(Math.max(0, Math.min(1, Number.isFinite(n) ? n : 0)))
  applyScores()
}
$("mode").onchange = () => {
  describeMode()
  if (!loaded || !current?.file || current.result.reason === "low_information") return
  if (current.logits && !!current.viewWinners === ($("mode").value !== "fast")) return applyScores()
  runV5(current)
}
for (let i = 1; i <= 25; i++) $("topk").add(new Option(String(i), String(i), i === 5, i === 5))
$("topk").onchange = $("cutoff").onchange = rankOptions
$("copyAll").onclick = () => copy(current.result.candidates.map((c) => c.tag).join(", "))
$("editTags").onclick = () => showTab("draft")
$("coverage").textContent = safe.artists.toLocaleString("ko")
$("modelState").textContent = "압축을 푼 폴더에서 mobile.lse5 또는 ONNX 파일을 선택하세요."
$("ranking").prepend($("safeModel"), $("tuning"), $("modeInfo"))
$("candidates").after($("rankActions"))
$("reason").textContent = "모델과 이미지를 열면 작가 태그를 자동으로 비교합니다."
$("status").textContent = "모델 필요"
function modelPanel(ready) {
  $("safeModel").classList.toggle("connected", ready)
  if (!current) {
    $("status").textContent = ready ? "모델 준비 완료" : "모델 필요"
    $("reason").textContent = ready
      ? "이미지를 열면 분석을 시작합니다."
      : "모델과 이미지를 열면 작가 태그를 자동으로 비교합니다."
  }
  if (ready) $("warning").after($("safeModel"))
  else $("ranking").prepend($("safeModel"))
}
$("warning").textContent = "점수는 후보 순위용입니다. 원작자나 작가별 혼합 비율을 확인할 수 없습니다."
$("intro").textContent = "이미지를 열면 분석 도구를 사용할 수 있습니다."
$("pairIntro").textContent = "다른 이미지를 열어 색과 선의 특징을 비교하세요."
$("about").textContent = "Lunaru Vision 5"
describeMode()
configureProfiles()
restoreWeight()
