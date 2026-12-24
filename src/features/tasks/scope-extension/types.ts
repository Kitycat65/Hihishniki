export type ScopeExtensionTargetDetail = {
  id: string
  file: string
  page_title: string
  label: string
  context: string
}

export type ScopeExtensionCandidate = ScopeExtensionTargetDetail & {
  kind: string
  content: string
  selector: string
  is_new_file: boolean
}

export type ScopeExtensionCandidatesResponse = {
  task_id: number
  project_id: number
  site_revision: string
  operation: string
  before: string
  after: string
  old_files: string[]
  old_targets: string[]
  remaining_slots: number
  can_edit_in_place: boolean
  creates_new_revision: boolean
  candidates: ScopeExtensionCandidate[]
}

export type ScopeExtensionPending = {
  request_id: string
  reason: string
  old_files: string[]
  added_files: string[]
  new_files: string[]
  old_targets: string[]
  added_targets: string[]
  new_targets: string[]
  target_details: ScopeExtensionTargetDetail[]
  site_revision: string
  requested_at: string
  source_version: number | null
}

export type ScopeExtensionHistoryItem = {
  id: number
  kind: 'scope_extension_requested' | 'scope_extension_approved' | 'scope_extension_cancelled'
  request_id: string
  reason: string
  comment: string
  old_files: string[]
  new_files: string[]
  linked_task_id?: number | null
  at: string
}

export type ScopeExtensionState = {
  eligible: boolean
  can_edit_in_place: boolean
  creates_new_revision: boolean
  has_pending: boolean
  pending: ScopeExtensionPending | null
  history: ScopeExtensionHistoryItem[]
  revision_from: { id: number; request_id: string; reason: string } | null
}
