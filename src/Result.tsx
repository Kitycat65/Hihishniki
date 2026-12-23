import { useEffect, useRef, useState, type ReactNode } from 'react'
import { CodeXml, Eye, X, Check, History, Undo2 } from 'lucide-react'
import { names, previewUrl, type Attempt, type FileDiff, type Task, type Undo } from './api'

export type Comparison = {kind:'review'; attempt:Attempt; token:string}
  | {kind:'archive'; attempt:Attempt} | {kind:'rollback'; undo:Undo}

export function Window({title,close,busy,error,children}:{
  title:string; close:()=>void; busy:boolean; error:string; children:ReactNode
}) {
  const ref = useRef<HTMLDialogElement>(null)
  useEffect(()=>{
    const dialog=ref.current!
    dialog.showModal()
    return ()=>dialog.close()
  },[])
  return <dialog ref={ref} aria-label={title} className="result-modal" onCancel={e=>{
    e.preventDefault()
    if(!busy)close()
  }}>
    <div className="result-header">
      <span>{title}</span>
      <button disabled={busy} className="result-close" aria-label="Закрыть окно" onClick={close}><X/></button>
    </div>
    {error && <div role="alert" className="task-notice notice-warning">{error}</div>}
    {children}
  </dialog>
}

// Both sides share a scroll container. Match lines even across insertions.
function Code({file}:{file:FileDiff}) {
  const [all,setAll]=useState(false)
  const before=file.before.split('\n'), after=file.after.split('\n')
  const rows=file.rows.map((_,i)=>i)
  const changed=rows.filter(i=>{
    const [a,b]=file.rows[i]
    return a===null || b===null || before[a]!==after[b]
  })
  const visible=all?rows:rows.filter(i=>changed.some(n=>Math.abs(i-n)<=4))
  return <div className="code-view">
    <div className="code-pair code-head">
      <div className="result-column-title">БЫЛО</div>
      <div className="result-column-title row-between">СТАЛО
        <button onClick={()=>setAll(!all)}>{all?'Только изменения':'Весь файл'}</button>
      </div>
    </div>
    {visible.map(i=><div key={i} className="code-pair">
      {[before,after].map((side,j)=>{
        const n=file.rows[i][j]
        const diff=changed.includes(i) && n!==null
        return <div key={j} className={'code-line '+(diff?(j?'code-added':'code-removed'):'')}>
          <span className="line-number">{n!==null?n+1:''}</span>
          <code>{diff?(j?'+ ':'− '):'  '}{n!==null?side[n]:''}</code>
        </div>
      })}
    </div>)}
  </div>
}

type Props={
  task:Task; comparison:Comparison; prefix:string; busy:boolean
  decide:(action:string,body:object)=>void; journal:()=>void
}
export default function Result({task,comparison:c,prefix,busy,decide,journal}:Props) {
  const [tab,setTab]=useState<'code'|'preview'>(task.visual && c.kind!=='archive'?'preview':'code')
  const [index,setIndex]=useState(0)
  const [comment,setComment]=useState('')
  const files=c.kind==='rollback'?c.undo.file_diffs:c.attempt.file_diffs
  const proposed=c.kind==='rollback'?c.undo.rollback_preview_url:c.kind==='review'?c.attempt.staging_preview_url:null
  const right=proposed && previewUrl(prefix,proposed,task,files[index]?.path)
  const left=previewUrl(prefix,task.live_preview_url,task,files[index]?.path)
  const returning=task.status==='rolled_back'
  const conflict=c.kind==='rollback' && !c.undo.can_rollback_cleanly
  return <>
    <div className="result-toolbar">
      <div className="result-tabs">
        <button className={tab==='code'?'active':''} onClick={()=>setTab('code')}><CodeXml/>Код · Было / Стало</button>
        {right && <button className={tab==='preview'?'active':''} onClick={()=>setTab('preview')}><Eye/>Предпросмотр сайта</button>}
      </div>
      <div className="result-files">
        {files.map((f,i)=><button key={f.path} className={i===index?'active':''}
          onClick={()=>setIndex(i)}>{f.path} (+{f.lines_added} / −{f.lines_removed})</button>)}
      </div>
    </div>
    {conflict && <p className="task-notice notice-warning">Есть более поздние изменения. Откат заблокирован.</p>}
    {tab==='preview' && right ? <div className="result-content" key={files[index]?.path}>
      <div className="result-column preview-column">
        <div className="result-column-title">БЫЛО · Рабочая версия</div>
        <iframe title="Сайт до изменений" sandbox="allow-scripts" src={left}/>
      </div>
      <div className="result-column preview-column">
        <div className="result-column-title">СТАЛО · {c.kind==='rollback'?(returning?'После возврата правки':'После отката'):c.attempt.mode==='test'?'Тест без ИИ':'Предложение агента'}</div>
        <iframe title="Сайт после изменений" sandbox="allow-scripts" src={right}/>
      </div>
    </div> : files[index] ? <Code file={files[index]} key={files[index].path}/> : <div className="empty-code">Нет изменений</div>}
    <div className="result-footer">
      {c.kind==='review' && <>
        <input aria-label="Комментарий" placeholder="Что исправить при доработке?" maxLength={1500}
          value={comment} onChange={e=>setComment(e.target.value)}/>
        <button className="result-reject" disabled={busy || comment.trim().length<3}
          onClick={()=>decide(c.attempt.id+'/reject',{comment:comment.trim()})}><X/>Отклонить с комментарием</button>
        <button className="result-accept" disabled={busy || !files.length}
          onClick={()=>decide(c.attempt.id+'/accept',{token:c.token})}><Check/>Принять правку №{c.attempt.number}</button>
      </>}
      {c.kind==='archive' && <>
        <span className="grow">{names[c.attempt.decision]} · Архивная копия кода</span>
        <button className="header-button" onClick={journal}><History/>Вернуться в журнал</button>
      </>}
      {c.kind==='rollback' && <>
        <span className="grow">Решение сохранится в журнале задачи.</span>
        <button className="result-accept" disabled={busy || conflict || !files.length}
          onClick={()=>decide(returning?'rollback/undo/confirm':'restore',{stage_id:c.undo.stage_id})}><Undo2/>{returning?'Подтвердить возврат':'Подтвердить откат'}</button>
      </>}
    </div>
  </>
}
