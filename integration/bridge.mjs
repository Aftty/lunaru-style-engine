// Imported by the optional Lunaru installer only when the user opens the Studio.
const MAX_IMAGE = 24 * 1024 * 1024
const fields = ["subject", "background", "light", "composition", "quality"]
function text(value, limit = 20000) {
  if (typeof value !== "string" || value.length > limit || value.includes("\0"))
    throw Error("초안의 글자 수와 내용을 확인하세요.")
  return value
}

export function validateDraft(raw) {
  if (!["pixai", "nai"].includes(raw?.format) || !Array.isArray(raw.artists) || raw.artists.length > 25)
    throw Error("프롬프트 형식을 확인하세요.")
  const draft = { format: raw.format, negative: {} }
  for (const field of fields) draft[field] = text(raw[field])
  for (const key of ["pixai", "nai"]) draft.negative[key] = text(raw.negative?.[key])
  draft.artists = raw.artists.map((a) => {
    const name = text(a?.name, 255)
    if (
      !name ||
      /[\s,:*\u0000-\u001f]/.test(name) ||
      !Number.isFinite(a.weight) ||
      a.weight < 0.1 ||
      a.weight > 3
    )
      throw Error("작가 태그와 가중치를 확인하세요.")
    return { name, weight: a.weight }
  })
  if (!draft.artists.length && !fields.some((f) => draft[f].trim()) && !draft.negative[draft.format].trim())
    throw Error("빈 초안은 보낼 수 없어요.")
  return draft
}

async function currentArt(src, signal) {
  const url = new URL(src)
  if (url.origin !== location.origin || !["https:", "http:", "blob:"].includes(url.protocol))
    throw Error("외부 작품은 자동으로 가져오지 않아요. 직접 이미지 파일을 선택하세요.")
  const response = await fetch(url, { signal, mode: "same-origin", redirect: "error", cache: "force-cache" })
  const type = response.headers.get("Content-Type")?.split(";")[0]
  if (
    !response.ok ||
    !["image/webp", "image/png", "image/jpeg"].includes(type) ||
    Number(response.headers.get("Content-Length")) > MAX_IMAGE
  )
    throw Error("지원되는 작품 파일을 직접 선택하세요.")
  const blob = await response.blob()
  if (!blob.size || blob.size > MAX_IMAGE) throw Error("작품 파일은 최대 24 MiB까지 지원해요.")
  return new File([blob], "lunaru." + type.split("/")[1], { type })
}

export function mountV3(host, src, importDraft, version = "V3") {
  if (!["V3", "V4", "V5"].includes(version)) throw Error("지원하는 분석기 버전을 선택하세요.")
  const controller = new AbortController()
  const { signal } = controller
  const modal = host.closest("dialog")
  const status = document.createElement("p")
  status.setAttribute("role", "status")
  status.textContent = version + "를 준비하고 있어요…"
  const frame = document.createElement("iframe")
  frame.title = "Lunaru Style Engine " + version
  frame.style.cssText = "display:block;width:100%;height:74dvh;border:none;border-radius:12px"
  frame.src = "/lse/" + version.toLowerCase() + ".html"
  let ready = false
  const close = () => {
    controller.abort()
    frame.remove()
  }
  modal.addEventListener("close", close, { once: true, signal })
  window.addEventListener(
    "message",
    async (event) => {
      if (
        event.origin !== location.origin ||
        event.source !== frame.contentWindow ||
        !frame.isConnected ||
        !modal.open ||
        !event.data
      )
        return
      try {
        if (!ready && event.data.type === "lse:ready") {
          ready = true
          status.hidden = true
          if (!src) return
          const file = await currentArt(src, signal)
          if (frame.isConnected && modal.open && !signal.aborted)
            frame.contentWindow.postMessage({ type: "lse:image", file }, location.origin)
        } else if (ready && event.data.type === "lse:prompt") {
          const draft = validateDraft(event.data.draft)
          const format = draft.format === "pixai" ? "PixAI" : "NovelAI"
          if (!confirm(format + " 프롬프트 초안을 가져올까요? 이 형식의 작성 중인 초안이 교체됩니다.")) return
          importDraft(draft)
          close()
        }
      } catch (error) {
        if (signal.aborted) return
        status.hidden = false
        status.textContent = error.message
      }
    },
    { signal },
  )
  host.replaceChildren(status, frame)
}
