import {useEffect, useRef, useState, type ReactNode} from 'react'
import {ArrowLeft, Download, Eye, FilePenLine, Printer, RefreshCw, X} from 'lucide-react'
import {api} from '../../../shared/api'
import {documentData, reconcile, start, type Draft, type Report} from './model'
import {asHtml, asText, download, originalText} from './export'
import {Selection} from './Selection'
import './report.css'

type Action = 'txt'|'html'|'print'|'original'|'refresh'
type State = {report:Report; draft:Draft}

// The report is a second modal inside the project overview. Escape closes only this one.
function ReportWindow({site,close,busy,children}:{
  site:string; close:()=>void; busy:boolean; children:ReactNode
}) {
  const ref = useRef<HTMLDialogElement>(null)
  useEffect(()=>{
    const dialog = ref.current!
    dialog.showModal()
    return ()=>dialog.close()
  },[])
  return <dialog className="result-modal" aria-label="Подготовить отчёт" ref={ref} onCancel={event=>{
    event.preventDefault()
    event.stopPropagation()
    if (!busy) close()
  }}>
    <div className="result-header">
      <span>Подготовить отчёт · {site}</span>
      <button className="result-close" aria-label="Закрыть отчёт" disabled={busy} onClick={close}><X/></button>
    </div>
    {children}
  </dialog>
}

export function CustomerReport({path}:{path:string}) {
  const [data,setData] = useState<State>()
  const [retry,setRetry] = useState(0)
  const [problem,setProblem] = useState(false)
  const [notice,setNotice] = useState('')
  const [busy,setBusy] = useState(false)
  const [open,setOpen] = useState(false)
  const [date,setDate] = useState('')
  const [ready,setReady] = useState(false)
  const frame = useRef<HTMLIFrameElement>(null)
  const active = useRef(false)
  useEffect(()=>{
    let current = true
    active.current = true
    api<Report>(path).then(report=>{
      if (current) setData({report,draft:start(report)})
    }).catch(()=>{if (current) setProblem(true)})
    return ()=>{current=false; active.current=false}
  },[path,retry])

  if (!data) return problem ? <p role="alert">Не удалось загрузить отчёт. <button className="header-button"
    onClick={()=>{setProblem(false);setRetry(retry+1)}}>Повторить загрузку</button></p> :
    <p role="status">Загружаем принятые задачи…</p>

  const {report,draft} = data
  const doc = date ? documentData(report,draft,date) : undefined
  const html = doc ? asHtml(doc) : ''
  const original = originalText(report)
  const count = draft.selected.length
  const incomplete = report.items.some(item=>draft.selected.includes(item.id) &&
    draft.edits[item.id] && !draft.edits[item.id].title.trim())
  const invalid = !count ? 'Выберите хотя бы одну задачу.' :
    !draft.title.trim() || incomplete ? 'Укажите заголовок и названия выбранных задач.' : ''

  function close() {
    setOpen(false)
    setDate('')
    setNotice('')
    setProblem(false)
  }

  async function check(action:Action) {
    if (busy) return
    setBusy(true)
    setProblem(false)
    setNotice('')
    try {
      const current = await api<Report>(path)
      if (!active.current) return
      const next = reconcile(report,current,draft)
      if (next.notice) {
        setData({report:current,draft:next.draft})
        setDate('')
        setNotice((action==='refresh'?'':'Экспорт остановлен. ')+next.notice+
          (open?' Проверьте выбор и откройте предпросмотр ещё раз.':' Проверьте обновлённый отчёт.'))
        return
      }
      if (action==='refresh') setNotice('Список актуален.')
      if (action==='original') download(original,'txt')
      if (doc && action==='txt') download(asText(doc),'txt')
      if (doc && action==='html') download(html,'html')
      if (doc && action==='print') {
        const target = frame.current?.contentWindow
        if (!target || !ready) throw Error()
        target.print()
      }
    } catch {
      if (active.current) setProblem(true)
    } finally {
      if (active.current) setBusy(false)
    }
  }

  const message = busy ? <p role="status">Сверяем задачи с сервером…</p> :
    problem ? <p role="alert">Не удалось завершить проверку или выгрузку. Данные не отправлены.{' '}
      <button className="header-button" onClick={()=>check('refresh')}>Повторить сверку</button></p> :
      notice && <p role="status">{notice}</p>

  return <>
    <div className="cr-entry">
      <details className="customer-report">
        <summary>Отчёт для заказчика · {report.items.length}</summary>
        {report.items.length ? <>
          <p>Полная версия со всеми обращениями. Проверьте текст заявок перед передачей заказчику.</p>
          <button className="header-button" disabled={busy} onClick={()=>check('original')}>Скачать отчёт (.txt)</button>
          <div className="report-text">{original}</div>
        </> : <p>Принятых правок пока нет.</p>}
      </details>
      <button className="header-button" disabled={busy} onClick={()=>{setNotice('');setProblem(false);setOpen(true)}}>
        <FilePenLine/>Подготовить отчёт</button>
    </div>
    {!open && message}
    {open && <ReportWindow site={report.site} close={close} busy={busy}>
      <div className="cr-work">
        <div className="cr-bar">
          <strong aria-live="polite">Выбрано {count} из {report.items.length}</strong>
          <div className="cr-actions">
            {doc ? <>
              <button className="header-button" disabled={busy} onClick={()=>{setDate('');setProblem(false)}}>
                <ArrowLeft/>К выбору</button>
              <button className="header-button" disabled={busy} onClick={()=>check('txt')}><Download/>Скачать TXT</button>
              <button className="header-button" disabled={busy} onClick={()=>check('html')}><Download/>Скачать HTML</button>
              <button className="header-button cr-primary" disabled={busy || !ready} onClick={()=>check('print')}>
                <Printer/>Печать / PDF</button>
            </> : <>
              <button className="header-button" disabled={busy} onClick={()=>check('refresh')}><RefreshCw/>Обновить список</button>
              <button className="header-button cr-primary" disabled={busy || !!invalid} onClick={()=>{
                setReady(false)
                setNotice('')
                setProblem(false)
                setDate(new Date().toLocaleDateString('ru-RU',{dateStyle:'long'}))
              }}><Eye/>Предпросмотр отчёта</button>
            </>}
          </div>
        </div>
        {message}
        {!doc && invalid && <p role="status">{invalid}</p>}
        {doc && <p>В документ войдут показанные ниже данные. Обращения {draft.requests?'включены':'скрыты'}.
          Для PDF выберите «Сохранить как PDF» в окне печати.</p>}
        <fieldset disabled={busy} hidden={!!doc} className="cr-scroll">
          <Selection report={report} draft={draft}
            update={patch=>setData({report,draft:{...draft,...patch}})}/>
        </fieldset>
        {doc && <iframe title="Отчёт для заказчика" ref={frame} sandbox="allow-same-origin allow-modals"
          srcDoc={html} onLoad={()=>setReady(true)}/>}
      </div>
    </ReportWindow>}
  </>
}
