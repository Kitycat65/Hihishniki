type Row = { text: string; before: number | null; after: number | null }
export type DiffHunk = { rows: Row[]; omitted: number }
type LineDiff = { hunks: DiffHunk[]; limited: boolean }

const maxCharacters = 240_000
const maxLines = 8_000
const maxCells = 240_000
const maxHunks = 24
const maxRows = 160
const context = 2

// Keep terminators so LF, CRLF, and the absence of a final newline stay distinguishable.
const lines = (text: string) => text.match(/[^\n]*\n|[^\n]+$/g) ?? []

export function lineDiff(previous: string, current: string): LineDiff {
  if (previous === current) return { hunks: [], limited: false }
  if (previous.length + current.length > maxCharacters) return { hunks: [], limited: true }
  const before = lines(previous)
  const after = lines(current)
  if (before.length + after.length > maxLines) return { hunks: [], limited: true }

  let start = 0
  while (start < before.length && start < after.length && before[start] === after[start]) start++
  let leftEnd = before.length
  let rightEnd = after.length
  while (leftEnd > start && rightEnd > start && before[leftEnd - 1] === after[rightEnd - 1]) {
    leftEnd--
    rightEnd--
  }

  const height = leftEnd - start + 1
  const width = rightEnd - start + 1
  if (height * width > maxCells) return { hunks: [], limited: true }
  const common = new Uint16Array(height * width)
  for (let left = height - 2; left >= 0; left--) {
    for (let right = width - 2; right >= 0; right--) {
      const cell = left * width + right
      common[cell] = before[start + left] === after[start + right]
        ? 1 + common[cell + width + 1] : Math.max(common[cell + width], common[cell + 1])
    }
  }

  const rows: Row[] = []
  for (let i = Math.max(0, start - context); i < start; i++) {
    rows.push({ text: before[i], before: i + 1, after: i + 1 })
  }
  let left = start
  let right = start
  while (left < leftEnd || right < rightEnd) {
    if (left < leftEnd && right < rightEnd && before[left] === after[right]) {
      rows.push({ text: before[left], before: ++left, after: ++right })
    } else {
      const cell = (left - start) * width + right - start
      if (left < leftEnd && (right === rightEnd || common[cell + width] >= common[cell + 1])) {
        rows.push({ text: before[left], before: ++left, after: null })
      } else {
        rows.push({ text: after[right], before: null, after: ++right })
      }
    }
  }
  for (let i = 0; i < context && leftEnd + i < before.length; i++) {
    rows.push({ text: before[leftEnd + i], before: leftEnd + i + 1, after: rightEnd + i + 1 })
  }

  const ranges: { start: number; end: number }[] = []
  for (const [index, row] of rows.entries()) {
    if (row.before !== null && row.after !== null) continue
    const from = Math.max(0, index - context)
    const to = Math.min(rows.length, index + context + 1)
    const last = ranges.at(-1)
    if (last && last.end >= from) last.end = to
    else ranges.push({ start: from, end: to })
  }
  return {
    hunks: ranges.slice(0, maxHunks).map(({ start, end }) => ({
      rows: rows.slice(start, Math.min(end, start + maxRows)),
      omitted: Math.max(0, end - start - maxRows),
    })),
    limited: ranges.length > maxHunks,
  }
}
