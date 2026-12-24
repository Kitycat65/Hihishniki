export const PREVIEW_SIZES = [
  [1280, 'Компьютер · 1280'],
  [960, 'Макет · 960'],
  [768, 'Планшет · 768'],
  [375, 'Телефон · 375'],
  [0, 'По ширине'],
] as const

const STORAGE_KEY = 'open-city-preview-size'
const ALLOWED = new Set<number>(PREVIEW_SIZES.map(([size]) => size))

export function readPreviewSize(): number {
  try {
    const raw = sessionStorage.getItem(STORAGE_KEY)
    if (raw !== null) {
      const value = Number(raw)
      if (ALLOWED.has(value)) return value
    }
  } catch {
    // Ignore storage access errors in restricted contexts.
  }
  return 1280
}

export function savePreviewSize(size: number) {
  try {
    if (ALLOWED.has(size)) sessionStorage.setItem(STORAGE_KEY, String(size))
  } catch {
    // Ignore storage access errors in restricted contexts.
  }
}

export function scaleFrame(container: Element, size: number) {
  const rect = container.getBoundingClientRect()
  if (!rect.width || !rect.height) return
  const frame = container.querySelector('iframe')
  if (!frame) return
  const scale = size ? Math.min(1, rect.width / size) : 1
  frame.style.width = size ? `${size}px` : '100%'
  frame.style.height = `${Math.floor(rect.height / scale)}px`
  frame.style.transform = `translateX(-50%) scale(${scale})`
}
