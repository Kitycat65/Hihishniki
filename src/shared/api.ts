export type Effect = 'text'|'background'|'frame'|'content'|'move'|'image'|'background-image'|'block'
export type Layout = 'note'|'list'|'table'|'cards'|'faq'
export type ImagePlacement = 'after'|'before'|'replace'
export type ImageAlign = 'left'|'center'|'right'
export type Visual = {
  copies?:string[]; layout?:Layout; target:string; revision:string; effect:Effect
  placement?:ImagePlacement; align?:ImageAlign; width?:number; offset_x?:number; offset_y?:number
}
export type VisualEdit = {visual:Visual; page:string; before:string; after:string; all_pages?:boolean; pages?:string[]}
export type Edit = {
  scope_change?: boolean
  visual?: Visual | null
  visual_edits?: VisualEdit[]
  anchor?: {target:string; revision:string; label:string} | null
  title: string; page: string; before: string; after: string; operation: 'label'|'color'|'typo'|'filter'|'year'|'form'|'visual'
  change: string; expected_result: string; answers: Record<string, string>; acceptance_checks: string[]
}
export type Site = {
  slug: string
  id: number
  name: string
  updated: number
}

export type Item = {
  id: number
  title: string
  status: string
  project_id: number
}

export type Home = {
  defense:boolean
  mode: string
  tasks: Item[]
  archived_tasks: Item[]
  messages: { id: string; text: string }[]
  preview: string
  sites: Site[]
  active_project_id: number | null
}
export type FileDiff = {
  path:string; before:string; after:string; lines_added:number; lines_removed:number
  rows:[number|null,number|null][]
}
export type Attempt = {
  id:number; number:number; decision:string; diff:string; comment:string; version:number|null
  mode:string; summary:string; staging_preview_url:string|null; file_diffs:FileDiff[]
  started_at:string; created_at:string; decided_at:string|null
}
export type Card = Edit & {files:string[]; questions:string[]; question_labels?:Record<string,string>}
export type ScopeLink = {id:number; title:string; status:string; forbidden?:boolean; created_at?:string}
export type ScopeClarification = {
  forbidden_reason: string
  forbidden_question: string
  categories: string[]
  mixed_request: boolean
  returned: boolean
  returned_at: string | null
  clarified_from: ScopeLink | null
  clarified_tasks: ScopeLink[]
}
export type Task = Item & Card & {
  auto_planned?:boolean
  dialogue:{message:string;response:string;mode:string;key:string;photo?:string;tool?:import("./toolHints").Choice}[]
  request_photo?: string | null
  photo?: string | null
  photo_effect?: 'image' | 'background-image' | null
  locations?:Record<string,string[]>
  scope_clarification?: ScopeClarification
  structured:boolean; has_suggestions:boolean; training:boolean; request_mode:'strict'|'free'; helper_reply:string; question_labels:Record<string,string>
  source_message:string; source_message_id:string; forbidden:boolean; live_preview_url:string
  created_at:string; updated_at:string; decline_reason:string; lesson_id:number|null
  attempts:Attempt[]
  versions:{at:string; confirmed:boolean; card:Card}[]
  journal:{id:number; at:string; text:string; kind:string; linked_task_id?:number; linked_title?:string}[]
}
export type Opinion = {verdict:'ok'|'concern'|'uncertain'; note:string}
export type Verification = {checks:{title:string;passed:boolean}[]; opinion:Opinion|null}
export type Review = Verification & {token:string; task:Task}
export type Undo = {
  stage_id:string; rollback_preview_url:string|null; file_diffs:FileDiff[]; can_rollback_cleanly:boolean
}

export function pagePath(path:string){
  return path.split('/').map(encodeURIComponent).join('/')
}

export function previewBase(url:string){
  return url.split('/').slice(0,4).join('/')+'/'
}

export function selectedLessonPages(task:Task) {
  const refs = task.visual_edits?.flatMap(edit=>edit.pages || []) || []
  return [...new Set(refs.filter(ref=>/^lesson\.html\?id=\d+$/.test(ref)))]
}

export function previewUrl(prefix:string, url:string, task:Task, file?:string) {
  const selected=file || task.files[0]
  const entry = (task.visual || task.visual_edits?.length) && selected ? (selected==='catalog.js' ? 'index.html' :
    selected==='lesson.html' ? selectedLessonPages(task)[0] || (task.training?'lesson.html?id=1':'lesson.html') : pagePath(selected)) :
    task.lesson_id ? 'lesson.html?id='+task.lesson_id :
    task.operation==='form' ? 'signup.html' :
    task.operation==='year' ? (file || 'index.html')+(file==='lesson.html'?'?id=1':'') : ''
  const page = entry ? previewBase(url)+entry : url
  return prefix+page
}

const formatter = new Intl.DateTimeFormat('ru-RU',{dateStyle:'short',timeStyle:'medium'})
export function time(value:string) {
  return formatter.format(new Date(value))
}

const hash = location.hash.slice(1)
if (hash) {
  sessionStorage.setItem('mvp',hash)
  history.replaceState(null,'','/')
}
function safeRandomId(): string {
  if (typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function') {
    return crypto.randomUUID()
  }
  if (typeof crypto !== 'undefined' && typeof crypto.getRandomValues === 'function') {
    const bytes = new Uint8Array(16)
    crypto.getRandomValues(bytes)
    return Array.from(bytes, b => b.toString(16).padStart(2, '0')).join('')
  }
  return `${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 10)}`
}

async function readJsonSafe(res: Response) {
  const text = await res.text()
  if (!text.trim()) return {}
  try {
    return JSON.parse(text)
  } catch {
    return { detail: `Сервер вернул неожиданный ответ (HTTP ${res.status}).` }
  }
}

export async function api<T>(path:string, body?:unknown):Promise<T> {
  const res = await fetch('/api/'+path, {
    headers:{'X-MVP':sessionStorage.getItem('mvp') || '', 'Content-Type':'application/json'},
    method:body === undefined?'GET':'POST',
    body:JSON.stringify(body),
    cache:'no-store',
  })
  if (res.status===403) throw Error('Откройте личную ссылку из окна запуска MVP в Терминале.')
  const result = await readJsonSafe(res)
  if (!res.ok) throw Error(typeof result.detail==='string' ? result.detail :
    result.detail?.message || 'Проверьте все поля и комментарий.')
  return result as T
}
export const names:Record<string,string> = {
  draft:'Черновик',confirmed:'Подтверждена',in_progress:'Генерация',review:'На проверке',
  rejected:'На доработке',accepted:'Принята', rolled_back:'Отменена',declined:'Отменена',
  pending:'Ожидает решения', blocked:'Заблокирована',
  'local-qwen3:8b':navigator.platform.startsWith('Mac')?'Qwen3 8B · на Mac':'Qwen3 8B · локально',
  'qwen-api':'Qwen · ТУСУР',
  'gemini-api':'Gemini API',
  test:'Тест · без ИИ',
}

export function modelLabel(mode?:string):string {
  if(!mode || mode==='test') return 'ИИ'
  if(mode==='gemini-api') return 'Gemini'
  if(mode==='local-qwen3:8b' || mode==='qwen-api') return 'Qwen'
  return 'ИИ'
}

export async function loadHome(
  projectId = Number(sessionStorage.getItem('active-site'))
): Promise<Home> {
  const path = projectId
    ? `home?project_id=${projectId}`
    : 'home'

  const data = await api<Home>(path)

  if (data.active_project_id !== null) {
    sessionStorage.setItem(
      'active-site',
      String(data.active_project_id)
    )
  } else {
    sessionStorage.removeItem('active-site')
  }

  return data
}

export type ZipEncoding = 'cp866' | 'cp437'
export class ZipEncodingRequired extends Error {
  choices: Record<ZipEncoding,string>
  constructor(choices: Record<ZipEncoding,string>) {
    super('Выберите кодировку имён файлов')
    this.choices = choices
  }
}

export async function uploadSite(file: File, encoding?: ZipEncoding) {
  const form = new FormData()

  form.append('file', file)
  if (encoding) form.append('legacy_encoding', encoding)
  form.append('name', file.name.replace(/\.zip$/i, ''))
  form.append('slug', `site-${safeRandomId()}`)

  return upload('upload',form)
}

export async function uploadAsset(id:number,file:File){
  const form=new FormData()
  form.append('file',file)
  return upload(id+'/assets',form)
}

export async function deleteAsset(id:number, filePath:string): Promise<{project_slug:string; path:string; commit_hash:string}> {
  const res = await fetch(`/api/projects/${id}/assets?path=${encodeURIComponent(filePath)}`, {
    method: 'DELETE',
    headers: { 'X-MVP': sessionStorage.getItem('mvp') || '' },
    cache: 'no-store',
  })
  if (res.status === 403) throw new Error('Откройте личную ссылку из окна запуска MVP в Терминале.')
  const data = await readJsonSafe(res)
  if (!res.ok) {
    throw new Error(typeof data.detail === 'string' ? data.detail : 'Не удалось удалить изображение.')
  }
  return data as {project_slug:string; path:string; commit_hash:string}
}

async function upload(path:string,form:FormData){
  const response = await fetch('/api/projects/'+path, {
    method: 'POST',
    headers: {
      'X-MVP': sessionStorage.getItem('mvp') || ''
    },
    body: form
  })

  if (response.status === 403) {
    throw new Error('Откройте личную ссылку из окна запуска MVP в Терминале.')
  }
  const data = await readJsonSafe(response)

  if (!response.ok) {
    if (path === 'upload' && response.status === 409 && data.detail?.code === 'zip_encoding') {
      throw new ZipEncodingRequired(data.detail)
    }
    throw new Error(
      typeof data.detail === 'string'
        ? data.detail
        : 'Не удалось загрузить файл'
    )
  }

  return data
}
