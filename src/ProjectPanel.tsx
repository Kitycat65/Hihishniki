import { useEffect, useState } from 'react'
import { FileImage, History, Plus } from 'lucide-react'
import { api, pagePath, time, uploadAsset, type Site } from './api'
import { Window } from './Result'

type Stats = {
  first_try:number; average_attempts:number|null; awaiting_answers:number
  total_tasks:number; accepted:number; rejected:number; rolled_back:number
  top_rejection_reasons:{reason:string;count:number}[]
}
type Report = {site:string;items:{
  id:number; title:string; request:string; page:string; change:string; result:string
  before:string; after:string; checks:string[]
}[]}

function CustomerReport({report}:{report:Report}){
  const text=['Отчёт по принятым правкам · '+report.site,
    ...report.items.map(t=>[
      '№'+t.id+' · '+t.title+' · '+t.page,
      'Просьба заказчика','«'+t.request+'»',
      'Что сделали',t.change,
      ...(t.before && t.after?[t.before+' → '+t.after]:[]),
      'Ожидаемый результат',t.result,
      'Как проверить',...t.checks.map(c=>'• '+c),
    ].join('\n'))].join('\n\n')
  function download(){
    const a=document.createElement('a')
    a.href=URL.createObjectURL(new Blob(['\uFEFF',text],{type:'text/plain;charset=utf-8'}))
    a.download='Отчёт по правкам.txt'
    a.click()
    setTimeout(()=>URL.revokeObjectURL(a.href),1000)
  }
  return <details className="customer-report">
    <summary>Отчёт для заказчика · {report.items.length}</summary>
    {report.items.length ? <>
      <p>Проверьте текст заявок перед передачей заказчику. Отменённые правки исключены.</p>
      <button className="header-button" onClick={download}>Скачать отчёт (.txt)</button>
      <div className="report-text">{text}</div>
    </>:<p>Принятых правок пока нет.</p>}
  </details>
}
type Entry = {
  task_numeric_id:number|null; commit_hash:string; short_commit:string; short_target:string
  label:string; source_origin:string; is_current:boolean; created_at:string
}
type Difference = {commit_hash:string; is_identical:boolean; changed_files:string[]; diff:string}
type Props = {
  site:Site; prefix:string; busy:boolean; error:string; close:()=>void; openTask:(id:number)=>void
}

export default function ProjectPanel({site,prefix,busy,error,close,openTask}:Props){
  const path='projects/'+site.id
  const [stats,setStats]=useState<Stats>()
  const [report,setReport]=useState<Report>()
  const [history,setHistory]=useState<Entry[]>([])
  const [photos,setPhotos]=useState<string[]>([])
  const [diff,setDiff]=useState<Difference>()
  const [loading,setLoading]=useState('')
  const [problem,setProblem]=useState('')
  const [uploaded,setUploaded]=useState('')
  const locked=busy || !!loading
  useEffect(()=>{
    let active=true
    Promise.all([api<Stats>(path+'/stats'),api<Entry[]>(path+'/journal'),api<{files:string[]}>(path),api<Report>(path+'/report')])
      .then(([stats,entries,project,report])=>{
        if(!active)return
        setStats(stats)
        setReport(report)
        setHistory(entries.reverse())
        setPhotos(project.files.filter(file=>/\.(jpe?g|png|gif|webp|svg)$/i.test(file)))
      }).catch(e=>{if(active)setProblem(e.message)})
    return ()=>{active=false}
  },[path,uploaded])
  async function add(file:File){
    if(locked)return
    setLoading('Загружаем изображение…')
    setProblem('')
    try{
      const data=await uploadAsset(site.id,file)
      setUploaded(data.path)
      setDiff(undefined)
    }catch(e){if(e instanceof Error)setProblem(e.message)}
    finally{setLoading('')}
  }
  async function compare(entry:Entry){
    if(locked)return
    if(entry.commit_hash===diff?.commit_hash){setDiff(undefined);return}
    setProblem('')
    setLoading('Сравниваем версии…')
    try{setDiff(await api<Difference>(path+'/diff/'+entry.commit_hash))}
    catch(e){if(e instanceof Error)setProblem(e.message)}
    finally{setLoading('')}
  }
  return <Window title={'Обзор сайта · '+site.name} close={close} busy={locked} error={problem || error}>
    <div className="project-panel">
      {stats ? <>
        <dl className="metrics">
          <div><dt>Всего задач</dt><dd>{stats.total_tasks}</dd></div>
          <div><dt>Принято</dt><dd>{stats.accepted}</dd></div>
          <div><dt>Отклонено и на доработке</dt><dd>{stats.rejected}</dd></div>
          <div><dt>Отменено</dt><dd>{stats.rolled_back}</dd></div>
          <div><dt>Принято с первой попытки</dt><dd>{stats.first_try}</dd></div>
          <div><dt>Среднее число попыток</dt><dd>{stats.average_attempts?.toLocaleString('ru-RU') ?? '—'}</dd></div>
          <div><dt>Ждут уточнения</dt><dd>{stats.awaiting_answers}</dd></div>
        </dl>
        <small>Среднее по задачам с запуском, включая заблокированные попытки. Ждут уточнения черновики с открытыми вопросами.</small>
        {report && <CustomerReport report={report}/>}
        {stats.top_rejection_reasons.length>0 && <details>
          <summary>Частые причины отказа и доработки</summary>
          {stats.top_rejection_reasons.map(r=><p key={r.reason}>{r.reason} · {r.count}</p>)}
        </details>}
        <div className="project-sections">
          <section>
            <h2><History size={20}/>История изменений</h2>
            {!history.length && <p>Здесь появятся принятые правки и откаты по всем задачам сайта.</p>}
            {history.map(item=><article key={item.commit_hash} id={'commit-'+item.short_commit}>
              <div className="row-between"><strong>{item.label==='Откачено'?'Правка отменена':item.label}</strong><small>{time(item.created_at)}</small></div>
              {item.task_numeric_id ? <button className="project-link" disabled={locked}
                onClick={()=>openTask(item.task_numeric_id!)}>{item.source_origin}</button> : <p>{item.source_origin}</p>}
              <div className="row-between">
                <small>Версия {item.short_commit}{item.short_target && ' · для '+item.short_target}</small>
                {item.is_current ? <span className="state accepted">Текущая</span> :
                  <button disabled={locked} className="header-button" onClick={()=>compare(item)}>
                    {diff?.commit_hash===item.commit_hash?'Скрыть сравнение':'Сравнить с текущей'}</button>}
              </div>
              {diff?.commit_hash===item.commit_hash && (diff.is_identical?<p>Содержимое совпадает.</p>:
                <><p>Изменённые файлы · {diff.changed_files.join(', ')}</p><pre>{diff.diff}</pre></>)}
            </article>)}
          </section>
          <section>
            <h2><FileImage size={20}/>Изображения</h2>
            <p>Сначала добавьте файл в библиотеку. Затем откройте «Выбрать на сайте» и вкладку «Картинка».</p>
            <label className="upload-site-button"><Plus size={16}/>Добавить изображение
              <input type="file" hidden accept=".jpg,.jpeg,.png,.gif,.webp,.svg" disabled={locked} onChange={event=>{
                const file=event.target.files?.[0]
                event.target.value=''
                if(file)void add(file)
              }}/>
            </label>
            <small>До 4 МБ · PNG, JPG, GIF, WebP, SVG</small>
            <p>Загрузка создаёт версию сайта. Если правка уже подготовлена, её придётся проверить заново. На странице картинка появится после приёмки.</p>
            {uploaded && <p role="status">Файл добавлен · {uploaded}</p>}
            <div className="photos">
              {photos.map(file=><figure key={file}><img loading="lazy" src={prefix+'/preview/live/'+site.slug+'/'+pagePath(file)} alt=""/>
                <figcaption>{file.split('/').at(-1)}</figcaption></figure>)}
            </div>
          </section>
        </div>
      </> : !problem && <p>Открываем обзор…</p>}
      {loading && <p role="status">{loading}</p>}
    </div>
  </Window>
}
