import { useEffect, useLayoutEffect, useRef, useState, type ReactNode } from 'react'
import { CodeXml, Eye, X, Check, History, Undo2 } from 'lucide-react'
import { api, type Verification, type Opinion, names, previewUrl, type Attempt, type FileDiff, type Task, type Undo } from './api'

export type Comparison = (Verification & {kind:'review'; attempt:Attempt; token:string})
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

type Measurement={width:number; overflow:boolean; buttons:{label:string;href:string}[]}
function PageCheck({left,right,task}:{left:string;right:string;task:Task}){
  const before=useRef<HTMLIFrameElement>(null)
  const after=useRef<HTMLIFrameElement>(null)
  const [original,setOriginal]=useState<Measurement>()
  const [draft,setDraft]=useState<Measurement>()
  const [timeout,setTimeoutFlag]=useState(false)
  useLayoutEffect(()=>{
    function receive(event:MessageEvent){
      if(event.origin!=='null' || event.data?.kind!=='page-check' || event.data.width!==375
        || !Array.isArray(event.data.buttons) || typeof event.data.overflow!=='boolean')return
      if(event.source===before.current?.contentWindow)setOriginal(event.data)
      if(event.source===after.current?.contentWindow)setDraft(event.data)
    }
    window.addEventListener('message',receive)
    const timer=setTimeout(()=>setTimeoutFlag(true),10000)
    return ()=>{window.removeEventListener('message',receive);clearTimeout(timer)}
  },[])
  const measure=(url:string)=>url+(url.includes('?')?'&':'?')+'measure=true'
  const buttons=original?.buttons || []
  const matches=draft && buttons.length>0 && draft.buttons.length===buttons.length &&
    buttons.every((b,i)=>b.href===draft.buttons[i]?.href && draft.buttons[i]?.label===task.after)
  return <>
    <div className="measure-frame" aria-hidden="true">
      <iframe ref={before} sandbox="allow-scripts" src={measure(left)} tabIndex={-1} title="Измерение исходной страницы"/>
      <iframe ref={after} sandbox="allow-scripts" src={measure(right)} tabIndex={-1} title="Измерение предложения"/>
    </div>
    {!draft || !original ? <p>{timeout?'Не удалось измерить страницу':'Проверяем ширину 375 px…'}</p>:<>
      <p className={draft.overflow?'notice-warning':'passed'}>{draft.overflow?'! Есть горизонтальная прокрутка':'✓ Нет горизонтальной прокрутки'} при 375 px</p>
      {task.operation==='label' && <p className={matches?'passed':'notice-warning'}>{matches?
        '✓ Новые подписи и прежние ссылки · '+buttons.length+' из '+buttons.length:'! Проверьте подписи и адреса кнопок'}</p>}
    </>}
  </>
}

type Props={
  task:Task; comparison:Comparison; prefix:string; busy:boolean
  decide:(action:string,body:object)=>void; journal:()=>void
}
export default function Result({task,comparison:c,prefix,busy,decide,journal}:Props) {
  const [marks,setMarks]=useState<number[]>([])
  const [opinion,setOpinion]=useState(c.kind==='review'?c.opinion:null)
  const [checking,setChecking]=useState(false)
  const [problem,setProblem]=useState('')
  async function examine(){
    if(c.kind!=='review' || checking)return
    setChecking(true)
    setProblem('')
    try{
      setOpinion(await api<Opinion>('tasks/'+task.id+'/'+c.attempt.id+'/examine',{token:c.token}))
    }catch(error){if(error instanceof Error)setProblem(error.message)}
    finally{setChecking(false)}
  }
  const [tab,setTab]=useState<'code'|'preview'|'checks'>(task.visual && c.kind!=='archive'?'preview':'code')
  const [reviewed,setReviewed]=useState<string[]>([])
  const [index,setIndex]=useState(0)
  const [comment,setComment]=useState('')
  const files=c.kind==='rollback'?c.undo.file_diffs:c.attempt.file_diffs
  const multi=!!task.visual?.copies?.length && c.kind==='review'
  const path=files[index]?.path
  const proposed=c.kind==='rollback'?c.undo.rollback_preview_url:c.kind==='review'?c.attempt.staging_preview_url:null
  const right=proposed && previewUrl(prefix,proposed,task,files[index]?.path)
  const left=previewUrl(prefix,task.live_preview_url,task,files[index]?.path)
  const returning=task.status==='rolled_back'
  const conflict=c.kind==='rollback' && !c.undo.can_rollback_cleanly
  return <>
    <div className="result-toolbar">
      <div className="result-tabs">
        <button className={tab==='code'?'active':''} onClick={()=>setTab('code')}><CodeXml/>Код · Было / Стало</button>
        {c.kind==='review' && <button className={tab==='checks'?'active':''} onClick={()=>setTab('checks')}>
          <Check/>Проверки{c.checks.some(x=>!x.passed)?' · есть замечания':''}</button>}
        {right && <button className={tab==='preview'?'active':''} onClick={()=>setTab('preview')}><Eye/>Предпросмотр сайта</button>}
      </div>
      <div className="result-files">
        {files.map((f,i)=><button key={f.path} className={i===index?'active':''}
          onClick={()=>setIndex(i)}>{f.path} (+{f.lines_added} / −{f.lines_removed})</button>)}
      </div>
    </div>
    {multi && path && <div className="file-check">
      <label><input type="checkbox" checked={reviewed.includes(path)} disabled={busy || tab==='checks'}
        onChange={e=>setReviewed(e.target.checked?[...reviewed,path]:reviewed.filter(p=>p!==path))}/> Проверил файл {path}</label>
      <span>{reviewed.length} из {files.length}</span>
    </div>}
    {conflict && <p className="task-notice notice-warning">Есть более поздние изменения. Откат заблокирован.</p>}
    {tab==='checks' && c.kind==='review' ? <div className="review-checks">
      <section><h3>Автоматические проверки</h3>
        {c.checks.map(item=><p key={item.title} className={item.passed?'passed':'notice-warning'}>
          {item.passed?'✓ ':'! '}{item.title}</p>)}
        {task.training && right && <PageCheck key={right} left={left} right={right} task={task}/>}
        <small>Внешний вид и работу страницы оцените в предпросмотре.</small>
      </section>
      <section><h3>Независимая проверка Qwen</h3>
        {c.attempt.mode==='test'?<p>Тестовый режим без модели.</p>:<>
          <p>Проверяющий получит подтверждённое задание и разницу в коде этой попытки.</p>
          <button className="header-button" disabled={busy || checking} onClick={examine}>
            {checking?'Сравниваем с карточкой…':opinion?'Проверить ещё раз':'Проверить с Qwen'}</button>
          {problem && <p role="alert">{problem}</p>}
          {opinion && <blockquote><strong>{{ok:'Лишних изменений не замечено',concern:'Есть замечания',uncertain:'Нужна ручная проверка'}[opinion.verdict]}</strong><p>{opinion.note}</p></blockquote>}
        </>}
      </section>
      <section><h3>Проверяю лично · {marks.length} из {task.acceptance_checks.length}</h3>
        {task.acceptance_checks.map((text,i)=><label key={i}>
          <input type="checkbox" checked={marks.includes(i)} disabled={busy}
            onChange={e=>setMarks(e.target.checked?[...marks,i]:marks.filter(k=>k!==i))}/>{text}</label>)}
        <small>Отметки попадут в журнал при приёмке.</small>
      </section>
    </div> : tab==='preview' && right ? <div className="result-content" key={files[index]?.path}>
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
        <button className="result-reject" disabled={busy || checking || comment.trim().length<3}
          onClick={()=>decide(c.attempt.id+'/reject',{comment:comment.trim()})}><X/>Отклонить с комментарием</button>
        <button className="result-accept" disabled={busy || checking || !files.length || (multi && reviewed.length!==files.length)}
          onClick={()=>decide(c.attempt.id+'/accept',{token:c.token,marks,reviewed_files:reviewed})}><Check/>Принять правку №{c.attempt.number}</button>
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
