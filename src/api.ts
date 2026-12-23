export type Edit = {
  title: string; page: string; before: string; after: string; operation: 'label'|'color'|'typo'|'filter'|'year'
  change: string; expected_result: string; answers: Record<string, string>; acceptance_checks: string[]
}
export type Item = {id:number; title:string; status:string}
export type Home = {
  mode:string; tasks:Item[]; messages:{id:string;text:string}[]; preview:string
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
export type Card = Edit & {files:string[]; questions:string[]}
export type Task = Item & Card & {
  source_message:string; source_message_id:string; forbidden:boolean; live_preview_url:string
  created_at:string; updated_at:string; decline_reason:string; lesson_id:number|null
  attempts:Attempt[]
  versions:{at:string; confirmed:boolean; card:Card}[]
  journal:{id:number; at:string; text:string; kind:string}[]
}
export type Review = {token:string; task:Task}
export type Undo = {
  stage_id:string; rollback_preview_url:string|null; file_diffs:FileDiff[]; can_rollback_cleanly:boolean
}

export function previewUrl(prefix:string, url:string, task:Task, file='index.html') {
  const entry = task.lesson_id ? 'lesson.html?id='+task.lesson_id :
    task.operation==='year' ? file+(file==='lesson.html'?'?id=1':'') : ''
  const page = entry ? url.slice(0,url.lastIndexOf('/')+1)+entry : url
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
export async function api<T>(path:string, body?:unknown):Promise<T> {
  const res = await fetch('/api/'+path, {
    headers:{'X-MVP':sessionStorage.getItem('mvp') || '', 'Content-Type':'application/json'},
    method:body === undefined?'GET':'POST',
    body:JSON.stringify(body),
    cache:'no-store',
  })
  if (res.status===403) throw Error('Откройте личную ссылку из окна запуска MVP в Терминале.')
  const result = await res.json()
  if (!res.ok) throw Error(typeof result.detail==='string' ? result.detail :
    result.detail?.message || 'Проверьте все поля и комментарий.')
  return result
}
export const names:Record<string,string> = {
  draft:'Черновик',confirmed:'Подтверждена',in_progress:'Генерация',review:'На проверке',
  rejected:'На доработке',accepted:'Принята', rolled_back:'Отменена',declined:'Отказ',
  pending:'Ожидает решения', blocked:'Заблокирована',
  'local-qwen3:8b':'Qwen3 8B · на Mac','qwen-api':'Qwen · ТУСУР',test:'Тест · без ИИ',
}
