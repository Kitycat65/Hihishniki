export type Item = {
  id:number; title:string; request:string; page:string; change:string; result:string
  before:string; after:string; checks:string[]
}
export type Report = {site:string; items:Item[]}
export type Draft = {
  title:string; intro:string; requests:boolean
  selected:number[]; edits:Record<number,Item>
}

export function start(report:Report):Draft {
  return {title:'Отчёт по принятым правкам',intro:'',requests:false,
    selected:report.items.map(item=>item.id),edits:{}}
}

export function search(items:Item[],query:string,page:string) {
  const value = query.trim().toLowerCase().replace(/^№\s*/,'')
  return items.filter(item=>(!page || item.page===page) &&
    (String(item.id).includes(value) || item.title.toLowerCase().includes(value) ||
      item.page.toLowerCase().includes(value)))
}

export function byPage(items:Item[]) {
  const groups = new Map<string,Item[]>()
  for (const item of items) {
    const group = groups.get(item.page)
    if (group) group.push(item)
    else groups.set(item.page,[item])
  }
  return [...groups]
}

// Compare the server snapshots, never the edited copy. Reconfirm changed rows by selecting them again.
function same(a:Item,b:Item) {
  return a.title===b.title && a.page===b.page && a.request===b.request && a.change===b.change &&
    a.result===b.result && a.before===b.before && a.after===b.after &&
    a.checks.length===b.checks.length && a.checks.every((v,i)=>v===b.checks[i])
}

export function reconcile(previous:Report,current:Report,draft:Draft) {
  const old = new Map(previous.items.map(item=>[item.id,item]))
  const fresh = new Map(current.items.map(item=>[item.id,item]))
  const removed = previous.items.filter(item=>!fresh.has(item.id))
  const changed = current.items.filter(item=>{
    const prior = old.get(item.id)
    return prior && !same(prior,item)
  })
  const added = current.items.filter(item=>!old.has(item.id))
  const affected = new Set([...removed,...changed].map(item=>item.id))
  const edits = {...draft.edits}
  for (const id of affected) delete edits[id]
  const ids = (rows:Item[])=>rows.map(item=>'№'+item.id).join(', ')
  const messages = [
    previous.site!==current.site && 'Название проекта изменилось.',
    removed.length && 'Больше не приняты '+ids(removed)+'.',
    changed.length && 'Данные изменились у '+ids(changed)+'. Выберите их заново после проверки.',
    added.length && 'Стали доступны '+ids(added)+'.'
  ].filter(Boolean)
  return {
    notice:messages.join(' '),
    draft:{...draft,edits,selected:draft.selected.filter(id=>!affected.has(id))}
  }
}

// A copied cabinet link may carry a temporary access code, even inside a text field.
function publicText(text:string) {
  if (/^\s*(?:<!doctype\s+html\b|<html\b)/i.test(text)) return '[содержимое файла скрыто]'
  return text.replace(/(?:https?:\/\/[^\s/]+)?\/view\/[^\s<>]+|https?:\/\/(?:127\.0\.0\.1|localhost)(?::\d+)?\/[^\s<>]*|X-MVP\s*:\s*\S+/gi,
    '[служебные данные скрыты]')
}

// The customer document is built from an explicit list of report fields, never a project or task object.
export function documentData(report:Report,draft:Draft,date:string) {
  const chosen = new Set(draft.selected)
  const selected = report.items.filter(item=>chosen.has(item.id))
  const items = selected.map(original=>{
    const item = draft.edits[original.id] ?? original
    function copy(text:string) {
      return !draft.requests && original.request && text.includes(original.request)
        ? publicText(text.replaceAll(original.request,'[обращение скрыто]')) : publicText(text)
    }
    const fields = [
      ['Обращение заказчика',draft.requests ? item.request : ''],
      ['Что изменилось',item.change],['Было',item.before],['Стало',item.after],
      ['Ожидаемый результат',item.result],
      ['Как проверить',item.checks.filter(line=>line.trim()).map(line=>'• '+line).join('\n')]
    ].filter(([,value])=>value.trim()).map(([label,value])=>[label,copy(value)])
    return {id:original.id,page:publicText(original.page),title:copy(item.title),fields}
  })
  const summary = byPage(selected)
    .map(([page,rows])=>publicText(page)+' — '+rows.length).join(' · ')
  return {title:publicText(draft.title),site:publicText(report.site),date,intro:publicText(draft.intro),summary,items}
}

export type CustomerDocument = ReturnType<typeof documentData>
