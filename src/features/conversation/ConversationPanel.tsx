import {useId, useLayoutEffect, useRef, useState} from 'react'
import {ChevronLeft, List, MessageSquare, Plus, Search, SendHorizontal} from 'lucide-react'
import type {ConversationPanelProps} from './types'
import {Thread} from './Thread'
import './conversation.css'

const updated = new Intl.DateTimeFormat('ru-RU',{day:'numeric',month:'short',hour:'2-digit',minute:'2-digit'})
const limit = 4000
type Draft = {text:string; client_id?:string; pending?:boolean; failed?:boolean}

export function ConversationPanel(props:ConversationPanelProps) {
  // A project switch unmounts all drafts, scroll anchors and pending handlers together.
  return <ProjectConversation key={props.projectId} {...props}/>
}

function ProjectConversation(props:ConversationPanelProps) {
  const {projectId,projectName,activeId,conversations,page,onSend,busy,error} = props
  const [query,setQuery] = useState('')
  const [expanded,setExpanded] = useState(false)
  const [drafts,setDrafts] = useState<Record<string,Draft>>({})
  const locks = useRef(new Set<string>())
  const input = useRef<HTMLTextAreaElement>(null)
  const search = useRef<HTMLInputElement>(null)
  const toggle = useRef<HTMLButtonElement>(null)
  const listId = useId()
  const hintId = useId()
  const key = String(activeId)
  const draft = drafts[key] ?? {text:''}
  const length = Array.from(draft.text).length
  const list = conversations.filter(c=>c.project_id===projectId)
    .sort((a,b)=>Date.parse(b.updated_at)-Date.parse(a.updated_at) || b.id-a.id)
  const active = list.find(c=>c.id===activeId)
  const visible = list.filter(c=>c.title.toLowerCase().includes(query.trim().toLowerCase()))
  const unavailable = activeId!==null && !active
  const invalid = length>limit || !draft.text.trim()
  const blocked = busy || draft.pending || unavailable
  const rows = new Map(page.items.filter(m=>active && m.conversation_id===active.id).map(m=>[m.seq,m]))
  const items = [...rows.values()].sort((a,b)=>a.seq-b.seq)
  const cursor = page.has_more && items.length && page.next_before_seq===items[0].seq
    ? page.next_before_seq : null

  useLayoutEffect(()=>{
    const field = input.current
    if (!field) return
    field.style.height='auto'
    field.style.height=field.scrollHeight+'px'
  },[key,draft.text,expanded])

  function navigate(id:number|null) {
    setExpanded(false)
    setQuery('')
    if (id===null) props.onNew()
    else props.onSelect(id)
    requestAnimationFrame(()=>input.current?.focus())
  }

  async function send() {
    if (invalid || blocked || locks.current.has(key)) return
    locks.current.add(key)
    const payload = {text:draft.text,client_id:draft.client_id ?? crypto.randomUUID()}
    setDrafts(prev=>({...prev,[key]:{...payload,pending:true}}))
    try {
      await onSend(payload)
      setDrafts(prev=>({...prev,[key]:{text:''}}))
    } catch {
      setDrafts(prev=>({...prev,[key]:{...payload,failed:true}}))
    } finally {
      locks.current.delete(key)
    }
  }

  return <section className="conversation-ui" aria-label={'Переписка · '+projectName}>
    <div className="cv-layout" data-expanded={expanded}>
      <nav className="cv-side" aria-label="Разговоры" id={listId} onKeyDown={event=>{
        if (expanded && event.key==='Escape') {
          setExpanded(false)
          requestAnimationFrame(()=>toggle.current?.focus())
        }
      }}>
        <div className="cv-row">
          <h2>Разговоры</h2>
          <button type="button" className="cv-toggle" aria-label="Вернуться к переписке"
            onClick={()=>{setExpanded(false);requestAnimationFrame(()=>toggle.current?.focus())}}><ChevronLeft/></button>
        </div>
        <button type="button" className="cv-primary" onClick={()=>navigate(null)}><Plus/>Новый разговор</button>
        <label className="cv-search"><Search/>
          <input ref={search} type="search" aria-label="Поиск разговоров" placeholder="Поиск по названию"
            value={query} onChange={event=>setQuery(event.target.value)}/>
        </label>
        <div className="cv-list">
          {visible.map(c=><button type="button" key={c.id} aria-current={activeId===c.id?'true':undefined}
            onClick={()=>navigate(c.id)}>
            <MessageSquare/><span>{c.title}<time dateTime={c.updated_at}>{updated.format(new Date(c.updated_at))}</time></span>
          </button>)}
          {!visible.length && <p>{query?'Ничего не найдено':busy?'Загружаем…':'Разговоров пока нет'}</p>}
        </div>
      </nav>
      <div className="cv-main">
        <header className="cv-header">
          <button type="button" className="cv-toggle" ref={toggle} aria-label="Показать разговоры"
            aria-expanded={expanded} aria-controls={listId} onClick={()=>{
              setExpanded(true)
              requestAnimationFrame(()=>search.current?.focus())
            }}><List/></button>
          <div><small>{projectName}</small><h2>{active?.title ?? (unavailable?'Разговор недоступен':'Новый разговор')}</h2></div>
        </header>
        <Thread key={key} items={items} busy={busy} before={cursor} onLoadOlder={props.onLoadOlder}
          onOpenTask={props.onOpenTask} actionSlot={active && items.length ? props.actionSlot : null}
          unavailable={unavailable}/>
        <div className="cv-compose">
          {error && <p role="alert">{error}</p>}
          {draft.failed && <p role="alert">Не удалось отправить. Текст сохранён.</p>}
          {(busy || draft.pending) && <p role="status">{draft.pending?'Отправляем…':'Загрузка…'}</p>}
          <div className="cv-box">
            <textarea rows={1} ref={input} aria-label="Сообщение" aria-describedby={hintId}
              placeholder="Напишите сообщение…" value={draft.text} readOnly={!!draft.pending || unavailable}
              aria-invalid={length>limit} onChange={event=>{
                const text = event.target.value
                setDrafts(prev=>({...prev,[key]:{text}}))
              }} onKeyDown={event=>{
                if (event.key!=='Enter' || event.shiftKey || event.nativeEvent.isComposing || event.keyCode===229) return
                event.preventDefault()
                if (!event.repeat) void send()
              }}/>
            {!unavailable && props.dictationSlot}
            <button type="button" className="cv-primary" disabled={blocked || invalid}
              aria-label={draft.failed?'Повторить отправку':'Отправить сообщение'} onClick={()=>void send()}>
              {draft.failed?'Повторить':<SendHorizontal/>}
            </button>
          </div>
          <div id={hintId} className="cv-hint">
            {length>limit ? <span role="alert">Сократите сообщение</span> : <span>Shift + Enter · новая строка</span>}
            <span>{length} / {limit}</span>
          </div>
        </div>
      </div>
    </div>
  </section>
}
