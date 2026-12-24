import type { Attempt } from '../../../shared/api'

type SavedFile = { path: string; before?: string | null; after?: string | null }

export type SavedAttempt = Pick<Attempt, 'id' | 'number' | 'decision' | 'comment' | 'created_at' | 'decided_at'> & {
  file_diffs?: readonly SavedFile[] | null
  changed_files?: readonly string[] | null
}

type FileKind = 'same' | 'changed' | 'previous-only' | 'current-only' | 'missing'
type BaseKind = 'same' | 'different' | 'missing' | 'unavailable'

export type ComparedFile = {
  path: string
  kind: FileKind
  base: BaseKind
  previous?: string
  current?: string
}

export function earlierRejections(attempts: readonly SavedAttempt[], viewed: SavedAttempt) {
  return attempts.filter(attempt => attempt.decision === 'rejected' &&
    attempt.number < viewed.number && attempt.id !== viewed.id)
    .sort((left, right) => right.number - left.number || right.id - left.id)
}

function indexProposal(attempt: SavedAttempt) {
  const files = new Map<string, SavedFile>()
  const manifest = Array.isArray(attempt.changed_files) ? attempt.changed_files : undefined
  const entries = Array.isArray(attempt.file_diffs) ? attempt.file_diffs : []
  const paths = new Set((manifest ?? []).filter(path => typeof path === 'string' && path.length))
  let incomplete = !manifest || paths.size !== manifest.length || !entries.length
  for (const file of entries) {
    if (!file?.path || typeof file.path !== 'string' || files.has(file.path)) {
      incomplete = true
      continue
    }
    if (!paths.has(file.path) || typeof file.after !== 'string') incomplete = true
    files.set(file.path, file)
    paths.add(file.path)
  }
  if (paths.size !== files.size) incomplete = true
  return { files, paths, incomplete }
}

export function compareProposals(previous: SavedAttempt, current: SavedAttempt) {
  const older = indexProposal(previous)
  const newer = indexProposal(current)
  const failed = [previous, current].filter(attempt => attempt.decision === 'blocked')
  const paths = [...new Set([...older.paths, ...newer.paths])].sort()
  const files = paths.map((path): ComparedFile => {
    const old = older.files.get(path)
    const next = newer.files.get(path)
    const left = typeof old?.after === 'string' ? old.after : undefined
    const right = typeof next?.after === 'string' ? next.after : undefined
    const file = { path, previous: left, current: right }
    if (older.paths.has(path) && newer.paths.has(path)) {
      const base = typeof old?.before !== 'string' || typeof next?.before !== 'string' ? 'missing'
        : old.before === next.before ? 'same' : 'different'
      const kind = left === undefined || right === undefined ? 'missing' : left === right ? 'same' : 'changed'
      return { ...file, base, kind }
    }
    const kind = right !== undefined ? 'current-only' : left !== undefined ? 'previous-only' : 'missing'
    return { ...file, kind, base: 'unavailable' }
  })

  const differentBase = files.some(file => file.base === 'different')
  const missingData = older.incomplete || newer.incomplete || files.some(file => file.base === 'missing')
  const changed = files.filter(file => ['changed', 'previous-only', 'current-only'].includes(file.kind))
  const status = failed.length || differentBase || missingData ? 'incomplete'
    : changed.length ? 'changed' : 'same'
  return { status, files, changed, differentBase, missingData, failed }
}
